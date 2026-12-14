from uuid import uuid4
import pytest
from sqlalchemy.orm import Session
from app.api.operations import router
from app.core.config import settings
from app.models import Profile
from test_transactions import sample, funded


@pytest.mark.parametrize("role,listed", [(True,False), (False,True), (False,False)])
def test_no_staff_access(sample, role, listed, monkeypatch):
    c, uid, engine = sample
    c.app.include_router(router)
    monkeypatch.setattr(settings,"ADMIN_USER_IDS",str(uid) if listed else "")
    with Session(engine) as db:
        db.get(Profile,uid).is_admin = role
        db.commit()
    for route in ("overview","users","salaries",f"users/{uid}"):
        assert c.get("/admin/"+route).status_code == 403


def test_admin_read(funded, monkeypatch):
    c, uid, engine = funded
    c.app.include_router(router)
    monkeypatch.setattr(settings,"ADMIN_USER_IDS",str(uid))
    with Session(engine) as db:
        db.get(Profile, uid).is_admin = True
        db.add(Profile(id=uuid4(), email="other@example.org", is_active=True))
        db.commit()
    data=c.get("/admin/overview").json()
    assert data["users"]==2 and data["verified"]==1 and data["confirmed_salary_kobo"]==1000
    assert len(c.get("/admin/users?search=demo").json())==1
    assert c.get("/admin/users?search=%25").json()==[]
    res=c.get(f"/admin/users/{uid}")
    assert res.headers["cache-control"]=="no-store" and "0123456789" not in res.text
    key=res.json()["splits"][0]["id"]
    assert c.get(f"/admin/users/{uid}/splits/{key}").json()["beneficiary_pending_kobo"]==250
    assert c.get("/admin/salaries").json()[0]["amount_kobo"]==1000
    assert c.get("/admin/salaries?start=2026-01-02&end=2026-01-01").status_code==422


def test_admin_routes_registered():
    from app.main import app
    paths = app.openapi()["paths"]
    assert "get" in paths["/admin/overview"]
    assert all(set(routes) == {"get"} for path, routes in paths.items() if path.startswith("/admin/"))
