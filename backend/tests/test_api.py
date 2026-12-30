from datetime import datetime, timezone
from uuid import uuid4

import httpx
import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlmodel import Session

import main
import models
from models import Membership, Order, Organization


@pytest.fixture
def api(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path}/test.db"
    for module in (models, main):
        monkeypatch.setattr(module, "DATABASE_URL", url.replace("sqlite:", "sqlite+aiosqlite:"))
    config = Config("alembic.ini")
    command.upgrade(config, "head")
    command.downgrade(config, "6b1071ca2339")
    command.upgrade(config, "head")
    command.check(config)
    user, a, b, c = [uuid4() for _ in range(4)]
    with Session(create_engine(url)) as db:
        db.add_all(Organization(id=i, name=str(i)) for i in (a, b, c))
        db.flush()
        db.add(Membership(user_id=user, organization_id=a))
        for i, (buyer, seller, status, currency) in enumerate([
            (a, b, "completed", "USD"), (b, a, "delivered", "INR"),
            (a, b, "confirmed", "USD"), (b, a, "cancelled", "USD"),
            (b, c, "completed", "USD"),
        ]):
            db.add(Order(order_number=str(i), title="Steel", buyer_id=buyer,
                         seller_id=seller, status=status, currency=currency,
                         total_amount="10.20", created_at=datetime.now(timezone.utc)))
        db.commit()

    async def auth(self, url, headers):
        code = 200 if headers["Authorization"] == "Bearer valid" else 401
        return httpx.Response(code, json={"id": str(user)}, request=httpx.Request("GET", url))

    monkeypatch.setenv("SUPABASE_URL", "https://example.invalid")
    monkeypatch.setenv("SUPABASE_ANON_KEY", "test")
    monkeypatch.setattr(httpx.AsyncClient, "get", auth)
    with TestClient(main.app) as client:
        yield client, a, b


def test_dashboard(api):
    client, a, b = api
    assert client.get("/health").status_code == 200
    assert client.get("/docs").status_code == 200
    assert "/orders" in client.get("/openapi.json").json()["paths"]
    client.headers["X-Organization-ID"] = str(a)
    assert client.get("/orders").status_code == 401
    client.headers["Authorization"] = "Bearer invalid"
    assert client.get("/orders").status_code == 401
    client.headers["Authorization"] = "Bearer valid"
    assert len(client.get("/orders").json()) == 4
    assert len(client.get("/orders?as_buyer=true&status=confirmed").json()) == 1
    assert len(client.get("/orders?as_seller=true").json()) == 2
    assert client.get("/dashboard/overview").json() == {
        "ongoing": 1, "fulfilled": 2,
        "fulfilled_order_values": {"USD": "10.20", "INR": "10.20"}}
    client.headers["X-Organization-ID"] = str(b)
    for route in ("/orders", "/dashboard/overview"):
        assert client.get(route).status_code == 403


def test_catalog(api):
    client, a, b = api
    client.headers.update({"Authorization": "Bearer valid", "X-Organization-ID": str(a)})
    item = dict(name="Steel", category="Metal", currency="INR", unit="kg",
                unit_price="10.25", stock=30, moq=2)
    response = client.post("/products", json=item)
    assert response.status_code == 201
    assert client.get("/products").json() == [response.json()]
    path = "/products/" + response.json()["id"]
    publish = path + "/sync-listing"
    first = client.post(publish)
    assert first.status_code == 200
    listing = first.json()["listing_id"]
    assert client.post(publish).json()["listing_id"] == listing
    assert client.patch(path, json={"name": "Wire"}).status_code == 200
    feed = "/marketplace/listings"
    assert client.get(feed).json()[0]["title"] == "Wire"
    assert client.post(path + "/withdraw-listing").status_code == 200
    assert client.get(feed).json() == []
    assert client.post(publish).json()["listing_id"] == listing
    assert client.patch(path, json={"status": "Discontinued"}).status_code == 200
    assert client.get(feed).json() == []
    assert client.post(publish).status_code == 409
    assert client.patch(path, json={"stock": -1}).status_code == 422
    assert client.patch(path, json={"organization_id": str(b)}).status_code == 422
    assert client.patch(path, json={"status": "Active", "is_listed_on_marketplace": True}).status_code == 200
    assert client.delete(path).status_code == 204
    assert client.get(feed).json() == []
    assert client.get("/products").json() == []
