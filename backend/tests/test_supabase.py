import asyncio
import os
from uuid import uuid4

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

import main
from models import Membership, Organization


@pytest.mark.skipif(os.getenv("TEST_SUPABASE") != "1", reason="Opt-in live PostgreSQL test")
def test_supabase():
    assert main.DATABASE_URL.startswith("postgresql+asyncpg://")
    asyncio.run(check_catalog())


async def check_catalog():
    app = main.app
    user, owner, other = uuid4(), uuid4(), uuid4()
    async with main.lifespan(app), app.state.engine.connect() as conn:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                     base_url="http://test") as client:
            assert (await client.get("/health")).status_code == 200
            client.headers.update({"Authorization": "Bearer invalid", "X-Organization-ID": str(owner)})
            assert (await client.get("/products")).status_code == 401
            transaction = await conn.begin()
            try:
                await conn.execute(Organization.__table__.insert(), [
                    {"id": owner, "name": "Catalog test"}, {"id": other, "name": "Other test"}])
                await conn.execute(Membership.__table__.insert(), [
                    {"user_id": user, "organization_id": org} for org in (owner, other)])

                async def session():
                    async with AsyncSession(conn, join_transaction_mode="create_savepoint") as db:
                        yield db

                app.dependency_overrides[main.session] = session
                app.dependency_overrides[main.identity] = lambda: user
                response = await client.post("/products", json=dict(
                    name="Wire", category="Metal", unit="kg", currency="INR",
                    stock=10, moq=1, unit_price="2.50", is_listed_on_marketplace=True))
                assert response.status_code == 201
                path = "/products/" + response.json()["id"]
                listing = response.json()["listing_id"]
                assert listing
                client.headers["X-Organization-ID"] = str(other)
                assert (await client.patch(path, json={"stock": 1})).status_code == 404
                assert (await client.delete(path)).status_code == 404
                client.headers["X-Organization-ID"] = str(owner)
                assert (await client.post(path + "/withdraw-listing")).status_code == 200
                assert (await client.post(path + "/sync-listing")).json()["listing_id"] == listing
                assert (await client.delete(path)).status_code == 204
            finally:
                app.dependency_overrides.clear()
                await transaction.rollback()
            assert not await conn.scalar(select(Organization.id).where(Organization.id == owner))
