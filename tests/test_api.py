import os
import pytest

from datetime import datetime, timedelta, timezone
from fastapi.testclient import TestClient
from main import app

from helpers import new_client


cli = TestClient(app, headers={"X-API-Key": os.environ["API_KEY"]})

def test_client_crud_and_validation(db):
    r = cli.post("/api/clients", json=new_client(1))
    assert r.status_code == 201
    cid = r.json()["client_id"]
    assert cli.get(f"/api/clients/{cid}").json()["email"] == "api1@example.com"

    body = new_client(1) | {"full_name": "Новое Имя Клиента"}
    assert cli.put(f"/api/clients/{cid}", json=body).status_code == 200
    assert cli.get(f"/api/clients/{cid}").json()["full_name"] == "Новое Имя Клиента"

    assert cli.post("/api/clients", json=new_client(1) | {"email": "bad"}).status_code == 422
    assert cli.post("/api/clients", json=new_client(1)).status_code == 409
    assert cli.delete(f"/api/clients/{cid}").status_code == 200
    assert cli.get(f"/api/clients/{cid}").status_code == 404


def test_pagination_search_and_sort(db):
    for n in (1, 2, 3):
        cli.post("/api/clients", json=new_client(n))
    r = cli.get("/api/clients", params={"page_size": 2, "page": 1, "sort": "client_id", "order": "desc"}).json()
    assert r["total"] == 3 and len(r["items"]) == 2 and r["items"][0]["client_id"] == 3
    assert cli.get("/api/clients", params={"search": "api2@"}).json()["total"] == 1
    assert cli.get("/api/clients", params={"sort": "password"}).status_code == 400


def test_booking_scenario(db):
    cid = cli.post("/api/clients", json=new_client(1)).json()["client_id"]
    other = cli.post("/api/clients", json=new_client(2)).json()["client_id"]
    start = (datetime.now(timezone.utc) + timedelta(hours=30)).replace(minute=0, second=0, microsecond=0)
    cls = cli.post("/api/classes", json={"class_type_id": 1, "trainer_id": 1, "hall_id": 1,
                                         "starts_at": start.isoformat(), "capacity": 5})
    assert cls.status_code == 201
    class_id = cls.json()["class_id"]


    r = cli.post("/api/bookings", json={"client_id": cid, "class_id": class_id})
    assert r.status_code == 409 and "абонемента" in r.json()["detail"]


    assert cli.post("/api/memberships", json={"client_id": cid, "type_id": 4, "method": "card"}).status_code == 201
    assert cli.post("/api/memberships", json={"client_id": cid, "type_id": 4, "method": "cash"}).status_code == 409

    b = cli.post("/api/bookings", json={"client_id": cid, "class_id": class_id})
    assert b.status_code == 201
    booking_id = b.json()["booking_id"]
    assert cli.get("/api/bookings", params={"client_id": cid}).json()["total"] == 1

    sched = cli.get("/api/classes", params={"only_free": True}).json()["items"]
    assert sched[0]["taken"] == 1 and sched[0]["free_seats"] == 4

    assert cli.post(f"/api/bookings/{booking_id}/cancel").status_code == 200
    assert cli.post(f"/api/bookings/{booking_id}/cancel").status_code == 409
    assert cli.post("/api/bookings", json={"client_id": other, "class_id": class_id}).status_code == 409


def test_cancel_class_scenario(db):
    cid = cli.post("/api/clients", json=new_client(1)).json()["client_id"]
    cli.post("/api/memberships", json={"client_id": cid, "type_id": 4, "method": "card"})
    start = (datetime.now(timezone.utc) + timedelta(hours=30)).replace(minute=0, second=0, microsecond=0)
    class_id = cli.post("/api/classes", json={"class_type_id": 1, "trainer_id": 1, "hall_id": 1,
                                              "starts_at": start.isoformat(), "capacity": 5}).json()["class_id"]
    cli.post("/api/bookings", json={"client_id": cid, "class_id": class_id})
    r = cli.post(f"/api/classes/{class_id}/cancel")
    assert r.status_code == 200 and r.json()["cancelled_bookings"] == 1
    assert cli.get("/api/bookings", params={"client_id": cid, "status": "cancelled"}).json()["total"] == 1


def test_class_conflict_returns_409(db):
    start = (datetime.now(timezone.utc) + timedelta(hours=30)).replace(minute=0, second=0, microsecond=0)
    body = {"class_type_id": 1, "trainer_id": 1, "hall_id": 1, "starts_at": start.isoformat(), "capacity": 5}
    assert cli.post("/api/classes", json=body).status_code == 201
    assert cli.post("/api/classes", json=body).status_code == 409 


def test_reports(db):
    lst = cli.get("/api/reports").json()
    assert len(lst) == 8
    r = cli.get("/api/reports/q01")
    assert r.status_code == 200 and r.json()["rows"] == []
    assert cli.get("/api/reports/q99").status_code == 404
    assert cli.post("/api/reports/refresh").status_code == 200
    assert cli.get("/api/reports/monthly-revenue").status_code == 200
