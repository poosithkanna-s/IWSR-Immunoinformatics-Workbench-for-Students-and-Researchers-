import pytest
from app import db, limiter
from models import Analysis, User

SEQ_A = "MKTIIALSYIFCLVFADYKDDDDKAAAA"
SEQ_B = "GGSSGGSSGGSSWWYYFFLLIIVVRRKK"


# ---------- access control ----------
@pytest.mark.parametrize("path", [
    "/", "/diagnosis", "/antigen", "/interaction", "/history", "/account/delete", "/logout",
])
def test_private_pages_redirect_to_login(client, path):
    r = client.get(path)
    assert r.status_code == 302
    assert r.headers["Location"].endswith("/login")


@pytest.mark.parametrize("path", ["/login", "/register", "/privacy", "/static/style.css"])
def test_public_pages_open_without_login(client, path):
    assert client.get(path).status_code == 200


def test_there_is_no_admin_page(make_user):
    c = make_user()
    assert c.get("/admin").status_code == 404


def test_logged_in_user_skips_login_and_register_pages(make_user):
    c = make_user()
    assert c.get("/login").status_code == 302
    assert c.get("/register").status_code == 302


# ---------- registration and login ----------
def test_registration_requires_consent(client):
    r = client.post("/register", data={"email": "x@example.com", "password": "longenough1"})
    assert r.status_code == 200
    assert "Privacy Notice" in r.get_data(as_text=True)


def test_registration_rejects_short_password_and_bad_email(client):
    r = client.post("/register", data={"email": "x@example.com", "password": "short", "agree": "on"})
    assert "at least 8" in r.get_data(as_text=True)
    r = client.post("/register", data={"email": "not-an-email", "password": "longenough1", "agree": "on"})
    assert "valid email" in r.get_data(as_text=True)


def test_duplicate_email_rejected_case_insensitively(make_user, client):
    make_user("Dup@Example.com")
    r = client.post("/register", data={"email": "dup@example.com", "password": "longenough1", "agree": "on"})
    assert "already exists" in r.get_data(as_text=True)


def test_password_is_stored_hashed(make_user, app):
    make_user("h@example.com", "plain-text-pass-1")
    with app.app_context():
        user = db.session.execute(db.select(User).filter_by(email="h@example.com")).scalar()
        assert user.password_hash != "plain-text-pass-1"
        assert "plain-text-pass-1" not in user.password_hash


def test_login_wrong_and_right_password(make_user, client):
    make_user("l@example.com", "right-pass-123")
    r = client.post("/login", data={"email": "l@example.com", "password": "wrong-pass-123"})
    assert r.status_code == 200 and "Incorrect email or password" in r.get_data(as_text=True)
    r = client.post("/login", data={"email": "l@example.com", "password": "right-pass-123"})
    assert r.status_code == 302
    assert client.get("/history").status_code == 200


def test_logout_closes_the_session(make_user):
    c = make_user()
    assert c.get("/history").status_code == 200
    c.get("/logout")
    assert c.get("/history").status_code == 302


# ---------- each user sees only their own data ----------
def test_history_is_private_per_user(make_user):
    a = make_user("a@example.com")
    b = make_user("b@example.com")
    a.post("/antigen", data={"sequence": SEQ_A})
    b.post("/antigen", data={"sequence": SEQ_B})
    page_a = a.get("/history").get_data(as_text=True)
    page_b = b.get("/history").get_data(as_text=True)
    assert SEQ_A[:20] in page_a and SEQ_B[:20] not in page_a
    assert SEQ_B[:20] in page_b and SEQ_A[:20] not in page_b


def test_saved_result_has_no_bulky_profile(make_user, app):
    make_user().post("/antigen", data={"sequence": SEQ_A})
    with app.app_context():
        row = db.session.execute(db.select(Analysis)).scalars().first()
        assert row.user_id is not None
        assert "profile" not in row.result_json


# ---------- input validation ----------
def test_antigen_validation(make_user):
    c = make_user()
    assert "at least 20" in c.post("/antigen", data={"sequence": "MKTIIALSYIF"}).get_data(as_text=True)
    assert "Invalid amino-acid" in c.post("/antigen", data={"sequence": SEQ_A + "X1"}).get_data(as_text=True)
    assert "Enter a protein sequence" in c.post("/antigen", data={"sequence": "   "}).get_data(as_text=True)
    assert "limited to 5000" in c.post("/antigen", data={"sequence": "A" * 5001}).get_data(as_text=True)


def test_antigen_accepts_fasta_header(make_user):
    r = make_user().post("/antigen", data={"sequence": ">demo\n" + SEQ_A})
    assert "Predicted antigenic regions" in r.get_data(as_text=True)


@pytest.mark.parametrize("bad", ["-5", "inf", "nan", "1e999", "abc", "200000"])
def test_simulator_rejects_bad_lab_values(make_user, bad):
    r = make_user().post("/diagnosis", data={"crp": bad})
    assert "valid numerical laboratory values" in r.get_data(as_text=True)


def test_simulator_accepts_valid_values(make_user):
    r = make_user().post("/diagnosis", data={"crp": "12", "rf": "30", "symptoms": ["joint pain"]})
    assert "Simulated scores" in r.get_data(as_text=True)


def test_interaction_validation(make_user):
    c = make_user()
    ok = c.post("/interaction", data={"seq_a": SEQ_A, "seq_b": SEQ_B})
    assert "Enter two valid" not in ok.get_data(as_text=True)
    assert "Alignment summary" in ok.get_data(as_text=True)
    bad = c.post("/interaction", data={"seq_a": SEQ_A, "seq_b": "A" * 2001})
    assert "limited to 2000" in bad.get_data(as_text=True)
    assert "Enter two valid" in c.post("/interaction", data={"seq_a": SEQ_A, "seq_b": SEQ_B + "X1"}).get_data(as_text=True)
    assert "at least 10" in c.post("/interaction", data={"seq_a": SEQ_A, "seq_b": "ACDE"}).get_data(as_text=True)


# ---------- account deletion ----------
def test_delete_account_removes_user_and_analyses(make_user, client, app):
    c = make_user("d@example.com", "delete-me-123")
    c.post("/antigen", data={"sequence": SEQ_A})
    r = c.post("/account/delete", data={"password": "wrong-password"})
    assert "Incorrect password" in r.get_data(as_text=True)
    r = c.post("/account/delete", data={"password": "delete-me-123"})
    assert r.status_code == 302
    with app.app_context():
        assert db.session.execute(db.select(User)).scalars().first() is None
        assert db.session.execute(db.select(Analysis)).scalars().first() is None
    r = client.post("/login", data={"email": "d@example.com", "password": "delete-me-123"})
    assert "Incorrect email or password" in r.get_data(as_text=True)


# ---------- security controls ----------
def test_login_is_rate_limited(make_user, client):
    make_user("r@example.com", "right-pass-123")
    limiter.enabled = True
    limiter.reset()
    codes = [client.post("/login", data={"email": "r@example.com", "password": "bad-pass-123"}).status_code
             for _ in range(6)]
    assert codes[:5] == [200] * 5
    assert codes[5] == 429


def test_forms_reject_missing_csrf_token(app, client):
    app.config["WTF_CSRF_ENABLED"] = True
    r = client.post("/register", data={"email": "c@example.com", "password": "longenough1", "agree": "on"})
    assert r.status_code == 400


def test_security_headers_present(client):
    r = client.get("/login")
    assert r.headers["X-Content-Type-Options"] == "nosniff"
    assert r.headers["X-Frame-Options"] == "DENY"
    assert r.headers["Cache-Control"] == "no-store"
    assert "Cache-Control" not in client.get("/static/style.css").headers or \
           client.get("/static/style.css").headers["Cache-Control"] != "no-store"
