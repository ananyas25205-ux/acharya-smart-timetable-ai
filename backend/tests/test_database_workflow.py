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


def test_in_app_batch_and_exports(client):
    fid="BATCH-"+uuid4().hex[:6]
    batch_res=client.post("/api/v1/faculty/batch",json={"mode":"upsert","items":[
        {"faculty_id":fid+"-1","faculty_name":"Batch Faculty One","department_code":"CSE","status":"Active"},
        {"faculty_id":fid+"-2","faculty_name":"Batch Faculty Two","department_code":"CSE","status":"Active"},
    ]})
    assert batch_res.status_code==201,batch_res.text
    assert batch_res.json()["count"]==2
    for suffix in ("-1","-2"):
        assert client.delete("/api/v1/faculty/"+fid+suffix).is_success
    versions=client.get("/api/v1/timetables").json()
    if versions:
        vid=versions[0]["id"]
        assert client.get(f"/api/v1/teaching-coverage?version_id={vid}").status_code==200
        assert client.get(f"/api/v1/exports/workload?version_id={vid}&format=json").status_code==200
        assert client.get(f"/api/v1/exports/teaching-coverage?version_id={vid}&format=json").status_code==200
        student_pdf=client.get(f"/api/v1/exports/timetable/pdf?version_id={vid}&view=section")
        assert student_pdf.status_code==200 and student_pdf.content.startswith(b"%PDF")
        teacher_pdf=client.get(f"/api/v1/exports/timetable/pdf?version_id={vid}&view=faculty")
        assert teacher_pdf.status_code==200 and teacher_pdf.content.startswith(b"%PDF")
        term=versions[0]["academic_term_id"]
        assert client.get(f"/api/v1/exports/solver-comparison?term={term}&format=json").status_code==200


def test_hod_approval_and_mail_profile(client,monkeypatch):
    from app import mailer
    uname="hod-"+uuid4().hex[:6]
    pw="HodTestPassword123!"
    assert client.post("/api/v1/users",json={"username":uname,"password":pw,"role":"hod","full_name":"Dr. HOD Test"}).status_code==201
    hod_client=TestClient(app)
    r=hod_client.post("/api/v1/auth/login",json={"username":uname,"password":pw})
    assert r.status_code==200 and r.json()["role"]=="hod"
    hod_client.headers["x-csrf-token"]=r.json()["csrf"]
    assert hod_client.post("/api/v1/faculty",json={"faculty_id":"NOPE","faculty_name":"Blocked"}).status_code==403

    versions=client.get("/api/v1/timetables").json()
    draft=next((v for v in versions if v["status"]=="Draft"),None)
    if draft:
        vid=draft["id"]
        assert client.post(f"/api/v1/timetables/{vid}/submit-approval",json={"note":"For HOD check"}).status_code==200
        assert client.post(f"/api/v1/timetables/{vid}/publish").status_code==409
        assert hod_client.post(f"/api/v1/timetables/{vid}/publish").status_code==403
        assert any(n["version_id"]==vid and not n["is_read"] for n in hod_client.get("/api/v1/notifications").json())
        app_res=hod_client.post(f"/api/v1/timetables/{vid}/approve",json={"note":"Approved by HOD"})
        assert app_res.status_code==200 and app_res.json()["status"]=="HOD Approved"
        assert client.get(f"/api/v1/timetables/{vid}").json()["status"]=="HOD Approved"
        assert any(n["version_id"]==vid and not n["is_read"] for n in client.get("/api/v1/notifications").json())
        pub_res=client.post(f"/api/v1/timetables/{vid}/publish")
        assert pub_res.status_code==200 and pub_res.json()["approved_by"]==uname

    assert client.patch("/api/v1/users/"+uname,json={"status":"Archived"}).is_success

    save_mail=client.put("/api/v1/profile/mail",json={
        "sender_name":"CSE Coordinator","sender_email":"coordinator@example.com",
        "smtp_host":"smtp.gmail.com","smtp_port":587,"use_tls":True,"password":"test-app-password"
    })
    assert save_mail.status_code==200
    profile=client.get("/api/v1/profile/mail").json()
    assert profile["has_password"] is True and "password" not in profile and "encrypted_password" not in profile

    sent_payloads=[]
    def fake_send(cfg,messages):
        sent_payloads.extend(messages)
        return [meta|{"status":"sent"} for meta,_ in messages]
    monkeypatch.setattr(mailer,"_send_messages",fake_send)
    versions=client.get("/api/v1/timetables").json()
    if versions:
        res=client.post("/api/v1/exports/email-faculty",json={"version_id":versions[0]["id"]})
        assert res.status_code==200,res.text
        for _,msg in sent_payloads:
            attachments=list(msg.iter_attachments())
            assert len(attachments)==1 and attachments[0].get_content().startswith(b"%PDF")
