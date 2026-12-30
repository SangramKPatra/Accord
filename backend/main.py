import os
from datetime import datetime, timezone
from typing import Annotated, Literal
from pydantic import BaseModel, ConfigDict, Field, create_model
from contextlib import asynccontextmanager
from decimal import Decimal
from uuid import UUID

import httpx
from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from models import DATABASE_URL, Membership, Order, Product, Listing


@asynccontextmanager
async def lifespan(app):
    app.state.engine = create_async_engine(DATABASE_URL)
    try:
        yield
    finally:
        await app.state.engine.dispose()


app = FastAPI(title="Accord", lifespan=lifespan)


async def session():
    async with AsyncSession(app.state.engine) as db:
        yield db


@app.get("/health")
async def health(db: AsyncSession = Depends(session)):
    await db.execute(text("SELECT 1 FROM memberships LIMIT 1"))
    return {"status": "ok"}


async def identity(token: HTTPAuthorizationCredentials = Depends(HTTPBearer())) -> UUID:
    url = os.getenv("SUPABASE_URL", "").rstrip("/")
    key = os.getenv("SUPABASE_ANON_KEY")
    if not url.startswith("https://") or not key:
        raise HTTPException(503, "Authentication unavailable")
    try:
        async with httpx.AsyncClient() as client:
            response = await client.get(
                f"{url}/auth/v1/user",
                headers={"apikey": key, "Authorization": f"Bearer {token.credentials}"},
            )
        if response.status_code in (401, 403):
            raise HTTPException(401, "Invalid session")
        response.raise_for_status()
        return UUID(response.json()["id"])
    except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError):
        raise HTTPException(503, "Authentication unavailable") from None


async def organization(
    x_organization_id: UUID = Header(),
    user: UUID = Depends(identity),
    db: AsyncSession = Depends(session),
) -> UUID:
    if not await db.get(Membership, (user, x_organization_id)):
        raise HTTPException(403, "Organization access denied")
    return x_organization_id


@app.get("/orders")
async def orders(
    status: str | None = None,
    as_buyer: bool = False,
    as_seller: bool = False,
    org: UUID = Depends(organization),
    db: AsyncSession = Depends(session),
) -> list[Order]:
    buyer, seller = Order.buyer_id == org, Order.seller_id == org
    scope = or_(buyer, seller)
    if as_buyer != as_seller:
        scope = buyer if as_buyer else seller
    query = select(Order).where(scope)
    if status is not None:
        query = query.where(Order.status == status)
    return list(await db.scalars(query.order_by(Order.created_at.desc(), Order.id)))


@app.get("/dashboard/overview")
async def overview(rows: list[Order] = Depends(orders)):
    totals: dict[str, Decimal] = {}
    ongoing = fulfilled = 0
    for row in rows:
        if row.status in ("delivered", "completed"):
            fulfilled += 1
            totals[row.currency] = totals.get(row.currency, Decimal(0)) + row.total_amount
        elif row.status != "cancelled":
            ongoing += 1
    return {"ongoing": ongoing, "fulfilled": fulfilled,
            "fulfilled_order_values": {k: str(v) for k, v in totals.items()}}


class ProductInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(min_length=1)
    category: str = Field(min_length=1)
    currency: str = Field(pattern="^[A-Z]{3}$")
    unit: str = Field(min_length=1)
    description: str = ""
    unit_price: Decimal = Field(ge=0, max_digits=18, decimal_places=4)
    stock: int = Field(ge=0)
    moq: int = Field(gt=0)
    stock_location: str | None = None
    status: Literal["Active", "Under Production", "On Hold", "Discontinued"] = "Active"
    is_listed_on_marketplace: bool = False


Org = Annotated[UUID, Depends(organization)]
DB = Annotated[AsyncSession, Depends(session)]


@app.get("/products")
async def products(org: Org, db: DB) -> list[Product]:
    return list(await db.scalars(select(Product).where(
        Product.organization_id == org).order_by(Product.name, Product.id)))


@app.post("/products", status_code=201)
async def create_product(data: ProductInput, org: Org, db: DB) -> Product:
    now = datetime.now(timezone.utc)
    product = Product(**data.model_dump(), organization_id=org, created_at=now, updated_at=now)
    db.add(product)
    await sync_listing(product, db)
    await db.commit()
    await db.refresh(product)
    return product


ProductPatch = create_model(
    "ProductPatch", __config__=ProductInput.model_config,
    **{name: (field.rebuild_annotation(), None)
       for name, field in ProductInput.model_fields.items()},
)


async def owned_product(product_id: UUID, org: Org, db: DB) -> Product:
    product = await db.scalar(select(Product).where(
        Product.id == product_id, Product.organization_id == org).with_for_update())
    if product is None:
        raise HTTPException(404, "Product not found")
    return product


Owned = Annotated[Product, Depends(owned_product)]


async def sync_listing(product: Product, db: AsyncSession):
    product.updated_at = datetime.now(timezone.utc)
    active = product.is_listed_on_marketplace
    if active and product.status == "Discontinued":
        raise HTTPException(409, "Reactivate the product before publishing")
    if product.listing_id:
        listing = await db.get(Listing, product.listing_id, with_for_update=True)
        if not listing or listing.organization_id != product.organization_id:
            raise HTTPException(409, "Invalid listing link")
    elif active:
        listing = Listing(organization_id=product.organization_id, created_at=product.updated_at)
        db.add(listing)
        product.listing_id = listing.id
    else:
        return
    listing.status = "active" if active else "withdrawn"
    if active:
        listing.title = product.name
        listing.description = product.description
        listing.category = product.category
        listing.currency = product.currency
        listing.unit = product.unit
        listing.price = product.unit_price
        listing.moq = product.moq


@app.patch("/products/{product_id}")
async def edit_product(data: ProductPatch, product: Owned, db: DB) -> Product:
    changes = data.model_dump(exclude_unset=True)
    if changes.get("status") == "Discontinued":
        changes.setdefault("is_listed_on_marketplace", False)
    for key, value in changes.items():
        setattr(product, key, value)
    await sync_listing(product, db)
    await db.commit()
    await db.refresh(product)
    return product


@app.post("/products/{product_id}/sync-listing")
async def publish(product: Owned, db: DB):
    action = "updated" if product.listing_id else "created"
    product.is_listed_on_marketplace = True
    await sync_listing(product, db)
    listing_id = product.listing_id
    await db.commit()
    return {"message": "Published", "listing_id": listing_id, "action": action}


@app.post("/products/{product_id}/withdraw-listing")
async def withdraw(product: Owned, db: DB):
    product.is_listed_on_marketplace = False
    await sync_listing(product, db)
    await db.commit()
    return {"message": "Withdrawn"}


@app.delete("/products/{product_id}", status_code=204)
async def remove_product(product: Owned, db: DB):
    product.is_listed_on_marketplace = False
    await sync_listing(product, db)
    await db.delete(product)
    await db.commit()


@app.get("/marketplace/listings")
async def listings(org: Org, db: DB) -> list[Listing]:
    return list(await db.scalars(select(Listing).where(
        Listing.status == "active").order_by(Listing.title, Listing.id)))
