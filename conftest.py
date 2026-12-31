import os
import tempfile

# Point the app at a throwaway database BEFORE app.py is imported,
# so the tests never touch instance/immunology.db.
_TMP = tempfile.mkdtemp(prefix="iwsr-test-")
os.environ["DATABASE_URL"] = "sqlite:///" + os.path.join(_TMP, "test.db").replace("\\", "/")
os.environ.pop("APP_ENV", None)

# Tests must never reach a real AI provider or read the real .env key:
# empty values stop python-dotenv from filling them in from a .env file.
for _name in ("LLM_API_KEY", "LLM_MODEL", "LLM_BASE_URL", "LLM_PROVIDER_NAME",
              "LLM_DAILY_LIMIT", "LLM_GLOBAL_DAILY_LIMIT"):
    os.environ[_name] = ""

import pytest
from app import app as flask_app, db, limiter


@pytest.fixture
def app():
    flask_app.config.update(TESTING=True, WTF_CSRF_ENABLED=False)
    limiter.enabled = False
    with flask_app.app_context():
        db.drop_all()
        db.create_all()
    yield flask_app
    limiter.enabled = False


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def make_user(app):
    """Return a function that registers a new account and returns its client (logged in)."""
    def _make(email="a@example.com", password="correct-horse-1"):
        c = app.test_client()
        r = c.post("/register", data={"email": email, "password": password, "agree": "on"})
        assert r.status_code == 302, "registration should redirect after success"
        return c
    return _make
