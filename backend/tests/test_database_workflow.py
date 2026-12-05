"""Integration checks require a migrated, seeded local database and test credentials."""
import io
import os
from uuid import uuid4
import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.db import ROOT
from app.workbooks import workbook
from app.scripts.seed_demo import dataset

@pytest.fixture
def client():
    if os.getenv("RUN_DATABASE_TESTS")!="1":
        pytest.skip("Set RUN_DATABASE_TESTS=1 against an isolated synthetic database.")
    c=TestClient(app)
    file=ROOT/".runtime"/"local-admin.txt"
    credentials=file.read_text().splitlines() if file.exists() else [os.environ["TEST_USER"],os.environ["TEST_PASSWORD"]]
    u=c.post("/api/v1/auth/login",json={"username":credentials[0],"password":credentials[1]})
    assert u.status_code==200
    c.headers["x-csrf-token"]=u.json()["csrf"]
    return c


def test_protected_and_auth(client):
    assert TestClient(app).get("/api/v1/faculty").status_code==401
    assert TestClient(app).post("/api/v1/auth/login",json={"username":"nobody","password":"invalid"}).status_code==401
    assert client.get("/api/v1/auth/me").status_code==200
    assert client.post("/api/v1/faculty",headers={"x-csrf-token":"bad"},json={}).status_code==403
    assert client.post("/api/v1/auth/logout").is_success
    assert client.get("/api/v1/auth/me").status_code==401


def test_import_transaction(client):
    rid="TEST-"+uuid4().hex[:8]
    base=dataset()["faculty"][0]|{"faculty_id":rid}
    data={"faculty":[base]}
    def preview(d):
        res=client.post("/api/v1/imports/validate",files={"file":("test.xlsx",workbook("master",d))})
        assert res.status_code==200,res.text
        return res.json()
    bad=data|{"faculty-allocations":[dataset()["faculty-allocations"][0]|{"allocation_id":"BAD-"+rid,"faculty_id":"MISSING"}]}
    check=preview(bad)
    assert check["errors"]
    assert client.post("/api/v1/imports/"+check["id"]+"/confirm").status_code==409
    assert not any(r["faculty_id"]==rid for r in client.get("/api/v1/faculty").json())
    good=preview(data)
    assert not good["errors"]
    for i in range(2):
        assert client.post("/api/v1/imports/"+good["id"]+"/confirm").is_success
    assert sum(r["faculty_id"]==rid for r in client.get("/api/v1/faculty").json())==1
    assert client.patch("/api/v1/faculty/"+rid,json={"faculty_name":"Updated synthetic member"}).is_success
    assert client.delete("/api/v1/faculty/"+rid).is_success
