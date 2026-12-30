import os
from datetime import datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import JSON
from sqlmodel import Field, SQLModel

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite+aiosqlite:///./accord.db")


class Organization(SQLModel, table=True):
    __tablename__ = "organizations"
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    name: str


class Membership(SQLModel, table=True):
    __tablename__ = "memberships"
    user_id: UUID = Field(primary_key=True)
    organization_id: UUID = Field(primary_key=True, foreign_key="organizations.id", index=True)


class Order(SQLModel, table=True):
    __tablename__ = "orders"
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    order_number: str = Field(unique=True)
    negotiation_id: UUID | None = Field(default=None, foreign_key="negotiations.id", index=True)
    rfq_bid_id: UUID | None = Field(default=None, foreign_key="rfq_bids.id", index=True)
    quantity: Decimal | None = None
    unit: str | None = None
    description: str | None = None
    payment_terms: str | None = None
    delivery: dict | None = Field(default=None, sa_type=JSON)
    provenance: dict | None = Field(default=None, sa_type=JSON)
    title: str
    buyer_id: UUID = Field(foreign_key="organizations.id", index=True)
    seller_id: UUID = Field(foreign_key="organizations.id", index=True)
    status: str
    currency: str
    total_amount: Decimal = Field(max_digits=18, decimal_places=2)
    created_at: datetime
    deadline: datetime | None = None


class Listing(SQLModel, table=True):
    __tablename__ = "listings"
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    organization_id: UUID = Field(foreign_key="organizations.id", index=True)
    title: str
    description: str = ""
    category: str
    currency: str
    unit: str
    price: Decimal = Field(max_digits=18, decimal_places=4)
    moq: int
    status: str
    created_at: datetime


class Product(SQLModel, table=True):
    __tablename__ = "products"
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    organization_id: UUID = Field(foreign_key="organizations.id", index=True)
    listing_id: UUID | None = Field(default=None, foreign_key="listings.id", unique=True)
    name: str
    description: str = ""
    category: str
    currency: str
    unit: str
    unit_price: Decimal = Field(max_digits=18, decimal_places=4)
    moq: int
    stock: int
    stock_location: str | None = None
    status: str
    is_listed_on_marketplace: bool = False
    created_at: datetime
    updated_at: datetime


class RFQ(SQLModel, table=True):
    __tablename__ = "rfqs"
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    buyer_id: UUID = Field(foreign_key="organizations.id", index=True)
    title: str
    description: str = ""
    category: str
    unit: str
    currency: str
    quantity_required: Decimal
    budget_min: Decimal | None = None
    budget_max: Decimal | None = None
    status: str
    provenance_requirement: str | None = None
    expires_at: datetime | None = None
    delivery_deadline: datetime | None = None
    location: str | None = None
    extra_requirements: dict | None = Field(default=None, sa_type=JSON)
    created_at: datetime


class RFQBid(SQLModel, table=True):
    __tablename__ = "rfq_bids"
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    rfq_id: UUID = Field(foreign_key="rfqs.id", index=True)
    supplier_id: UUID = Field(foreign_key="organizations.id", index=True)
    quantity_offered: Decimal
    price_per_unit: Decimal
    total_price: Decimal
    unit: str
    currency: str
    lead_time_days: int | None = None
    delivery_terms: str | None = None
    provenance: str | None = None
    proposal: str | None = None
    valid_until: datetime | None = None
    status: str
    created_at: datetime


class Negotiation(SQLModel, table=True):
    __tablename__ = "negotiations"
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    listing_id: UUID = Field(foreign_key="listings.id", index=True)
    buyer_id: UUID = Field(foreign_key="organizations.id", index=True)
    seller_id: UUID = Field(foreign_key="organizations.id", index=True)
    status: str
    created_at: datetime


class NegotiationBid(SQLModel, table=True):
    __tablename__ = "negotiation_bids"
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    negotiation_id: UUID = Field(foreign_key="negotiations.id", index=True)
    sender_id: UUID = Field(foreign_key="organizations.id", index=True)
    price: Decimal
    moq: int
    provenance_requirement: str | None = None
    terms: str | None = None
    created_at: datetime


class OrderStatusHistory(SQLModel, table=True):
    __tablename__ = "order_status_history"
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    order_id: UUID = Field(foreign_key="orders.id", index=True)
    status: str
    created_at: datetime


class OrderDocument(SQLModel, table=True):
    __tablename__ = "order_documents"
    id: UUID = Field(default_factory=uuid4, primary_key=True)
    order_id: UUID = Field(foreign_key="orders.id", index=True)
    storage_path: str
    created_at: datetime
