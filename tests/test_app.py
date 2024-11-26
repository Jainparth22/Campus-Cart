import io
import re

import pytest

from ssp import bcrypt, create_app, db
from ssp.auth import reset_token
from ssp.models import Carts, Catalog, Orders, Users

PASSWORD = "test-pass-1"
ADMIN = "admin-pass-1"


def make_app(tmp_path, monkeypatch, csrf=False):
    monkeypatch.setenv("ADMIN_PASSWORD", ADMIN)
    monkeypatch.delenv("MAIL_SERVER", raising=False)
    return create_app({
        "TESTING": True,
        "SECRET_KEY": "test-only-key",
        "SQLALCHEMY_DATABASE_URI": f"sqlite:///{(tmp_path / 'test.db').as_posix()}",
        "UPLOAD_FOLDER": str(tmp_path),
        "WTF_CSRF_ENABLED": csrf,
    })


@pytest.fixture
def app(tmp_path, monkeypatch):
    app = make_app(tmp_path, monkeypatch)
    with app.app_context():
        for email, role in (("alice@x.test", 1), ("bob@x.test", 1), ("store@x.test", 2), ("print@x.test", 2)):
            db.session.add(Users(name=email.split("@")[0], email=email, role_id=role, is_verified=True,
                                 password=bcrypt.generate_password_hash(PASSWORD).decode()))
        db.session.commit()
        store, printer = user("store@x.test"), user("print@x.test")
        db.session.add_all([
            Catalog(item_name="Notebook", price=60, stock=5, category="stationery", service_professional_id=store.id),
            Catalog(item_name="Print page", price=3, stock=100, category="printing", service_professional_id=printer.id),
        ])
        db.session.commit()
    return app


def user(email):
    return Users.query.filter_by(email=email).one()


def login(app, email, password=PASSWORD):
    client = app.test_client()
    res = client.post("/", data={"email": email, "password": password})
    assert res.status_code == 302, "login failed"
    return client


def item_id(app, name):
    with app.app_context():
        return Catalog.query.filter_by(item_name=name).one().id


def stock(app, name):
    with app.app_context():
        return Catalog.query.filter_by(item_name=name).one().stock


def wallet(app, email="alice@x.test"):
    with app.app_context():
        return user(email).wallet_balance


def orders(app):
    with app.app_context():
        return [(o.id, o.status, o.total_price, o.ssp_id, o.file_path) for o in Orders.query.order_by(Orders.id)]


def add(client, app, item, quantity, **extra):
    return client.post("/student/add_to_cart", data={"item_id": item_id(app, item), "quantity": quantity, **extra})


def checkout(client, mode="Wallet", file=None):
    data = {"payment_mode": mode}
    if file:
        data["print_file"] = (io.BytesIO(file[1]), file[0])
    return client.post("/student/confirm_order", data=data, content_type="multipart/form-data")


def test_price_comes_from_the_catalog(app):
    alice = login(app, "alice@x.test")
    assert add(alice, app, "Notebook", 2, price="0.01", name="Anything").status_code == 200
    checkout(alice)
    assert orders(app)[0][2] == 150  # 2 x 60 + 30 delivery
    assert wallet(app) == 5000 - 150
    assert stock(app, "Notebook") == 3


def test_bad_quantities_and_oversell_are_refused(app):
    alice, bob = login(app, "alice@x.test"), login(app, "bob@x.test")
    assert add(alice, app, "Notebook", 0).status_code == 400
    assert add(alice, app, "Notebook", -3).status_code == 400
    assert add(alice, app, "Notebook", 6).status_code == 409
    add(alice, app, "Notebook", 4)
    add(bob, app, "Notebook", 4)
    checkout(alice)
    checkout(bob)
    assert len(orders(app)) == 1
    assert stock(app, "Notebook") == 1
    assert wallet(app, "bob@x.test") == 5000
    with app.app_context():
        assert Carts.query.filter_by(user_id=user("bob@x.test").id).count() == 1  # kept for editing


def test_cancel_refunds_once_and_restocks(app):
    alice = login(app, "alice@x.test")
    add(alice, app, "Notebook", 2)
    checkout(alice)
    order = orders(app)[0][0]
    alice.post(f"/student/cancel_order/{order}")
    alice.post(f"/student/cancel_order/{order}")
    assert wallet(app) == 5000
    assert stock(app, "Notebook") == 5


def test_only_the_assigned_vendor_acts_and_only_in_order(app):
    alice, store, printer = login(app, "alice@x.test"), login(app, "store@x.test"), login(app, "print@x.test")
    add(alice, app, "Notebook", 1)
    checkout(alice)
    order = orders(app)[0][0]

    printer.post(f"/ssp/update_order_status/{order}", data={"status": "Accepted"})
    assert orders(app)[0][1] == "Pending"
    assert store.post(f"/ssp/complete_order/{order}").status_code == 409  # not accepted yet
    store.post(f"/ssp/update_order_status/{order}", data={"status": "Accepted", "eta": "10 min"})
    assert printer.post(f"/ssp/complete_order/{order}").status_code == 409
    assert store.post(f"/ssp/complete_order/{order}").status_code == 200

    alice.post(f"/student/cancel_order/{order}")
    assert orders(app)[0][1] == "Completed"
    alice.post(f"/student/rate_order/{order}", data={"rating": "5"})
    alice.post(f"/student/rate_order/{order}", data={"rating": "1"})
    with app.app_context():
        assert db.session.get(Orders, order).rating == 5


def test_rejection_refunds(app):
    alice, store = login(app, "alice@x.test"), login(app, "store@x.test")
    add(alice, app, "Notebook", 1)
    checkout(alice)
    store.post(f"/ssp/update_order_status/{orders(app)[0][0]}", data={"status": "Rejected"})
    assert wallet(app) == 5000
    assert stock(app, "Notebook") == 5


def test_print_files_are_split_by_vendor_and_private(app):
    alice, bob = login(app, "alice@x.test"), login(app, "bob@x.test")
    printer, store = login(app, "print@x.test"), login(app, "store@x.test")
    add(alice, app, "Notebook", 1)
    add(alice, app, "Print page", 2)

    checkout(alice)  # printing without a file
    checkout(alice, file=("page.html", b"<script>alert(1)</script>"))
    assert orders(app) == []

    checkout(alice, file=("notes.pdf", b"%PDF-1.4 test"))
    placed = orders(app)
    assert len(placed) == 2
    assert sum(o[2] for o in placed) == 60 + 6 + 30
    [with_file] = [o for o in placed if o[4]]
    url = f"/files/order/{with_file[0]}"

    own = alice.get(url)
    assert own.status_code == 200
    assert own.headers["Content-Disposition"].startswith("attachment")
    assert printer.get(url).status_code == 200
    assert bob.get(url).status_code == 404
    assert store.get(url).status_code == 404
    assert app.test_client().get(url).status_code == 302
    assert app.test_client().get(f"/static/uploads/{with_file[4]}").status_code == 404


def test_password_cannot_be_reset_by_knowing_the_email(app):
    stranger = app.test_client()
    assert stranger.get("/reset-password?email=alice@x.test").status_code == 404
    stranger.post("/forgot-password", data={"email": "alice@x.test"})
    assert stranger.post("/reset-password/made-up-token",
                         data={"new_password": "hijacked1", "confirm_password": "hijacked1"}).status_code == 302
    login(app, "alice@x.test")  # unchanged


def test_reset_link_works_once(app):
    with app.test_request_context():
        token = reset_token(user("alice@x.test"))
    client = app.test_client()
    form = {"new_password": "brand-new-1", "confirm_password": "brand-new-1"}
    assert client.get(f"/reset-password/{token}").status_code == 200
    client.post(f"/reset-password/{token}", data=form)
    login(app, "alice@x.test", "brand-new-1")
    client.post(f"/reset-password/{token}", data={"new_password": "again-000", "confirm_password": "again-000"})
    login(app, "alice@x.test", "brand-new-1")


def test_no_default_admin_password_and_admin_pages_render(app):
    assert app.test_client().post("/", data={"email": "admin@campuscart.com", "password": "admin123"}).status_code == 200
    admin = login(app, "admin@campuscart.com", ADMIN)
    for path in ("dashboard", "users", "catalog", "orders", "verify-users", "resolve-problems", "send_notification"):
        assert admin.get(f"/admin/{path}").status_code == 200, path
    with app.app_context():
        admin_id = user("admin@campuscart.com").id
    assert admin.post(f"/admin/reject_user/{admin_id}").status_code == 404


def test_every_page_renders(app):
    alice, store = login(app, "alice@x.test"), login(app, "store@x.test")
    add(alice, app, "Notebook", 1)
    for path in ("home", "profile", "grocery", "printing", "stationary", "cart", "orders", "notifications", "report_prblm"):
        assert alice.get(f"/student/{path}").status_code == 200, path
    checkout(alice)
    for path in ("dashboard", "order_requests", "active_orders", "profile", "edit_catalog", "report",
                 "notifications", "feedback"):
        assert store.get(f"/ssp/{path}").status_code == 200, path
    assert alice.get("/student/orders").status_code == 200


def test_posts_need_a_csrf_token(tmp_path, monkeypatch):
    client = make_app(tmp_path, monkeypatch, csrf=True).test_client()
    credentials = {"email": "admin@campuscart.com", "password": ADMIN}
    assert client.post("/", data=credentials).status_code == 400
    page = client.get("/").get_data(as_text=True)
    token = re.search(r'name="csrf_token" value="([^"]+)"', page).group(1)
    assert client.post("/", data={**credentials, "csrf_token": token}).status_code == 302
