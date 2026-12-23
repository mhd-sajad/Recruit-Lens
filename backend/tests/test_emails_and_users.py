"""No email leaves without approval, an approved one leaves once, and only admins manage accounts."""

import socketserver
import threading
from collections.abc import Iterator

import pytest
from httpx import AsyncClient, Response

from app.auth.security import create_access_token, hash_password
from app.config import settings
from app.db.models import Evaluation, Job, Resume, User
from app.db.session import AsyncSessionLocal

PASSWORD = "Password123!"


class Mailbox(socketserver.StreamRequestHandler):
    """The smallest mail server that accepts a message."""

    received: list[str] = []

    def handle(self) -> None:
        self.wfile.write(b"220 test\r\n")
        while line := self.rfile.readline():
            command = line[:4].upper()
            if command == b"DATA":
                self.wfile.write(b"354 go\r\n")
                lines = []
                while (text := self.rfile.readline()) != b".\r\n":
                    lines.append(text.decode())
                Mailbox.received.append("".join(lines))
            if command == b"QUIT":
                self.wfile.write(b"221 bye\r\n")
                return
            self.wfile.write(b"250 ok\r\n")


@pytest.fixture
def mailbox(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[str]]:
    Mailbox.received = []
    with socketserver.ThreadingTCPServer(("127.0.0.1", 0), Mailbox) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        monkeypatch.setattr(settings, "SMTP_HOST", "127.0.0.1")
        monkeypatch.setattr(settings, "SMTP_PORT", server.server_address[1])
        monkeypatch.setattr(settings, "SMTP_SECURITY", "none")
        monkeypatch.setattr(settings, "SMTP_FROM", "hr@example.com")
        yield Mailbox.received
        server.shutdown()


async def _user(
    role: str = "recruiter", email: str = "hr@example.com"
) -> tuple[str, dict[str, str]]:
    async with AsyncSessionLocal() as db:
        user = User(email=email, hashed_password=hash_password(PASSWORD), role=role)
        db.add(user)
        await db.commit()
        return user.id, {"Authorization": f"Bearer {create_access_token({'sub': user.id})}"}


async def _candidate(user_id: str) -> str:
    async with AsyncSessionLocal() as db:
        job = Job(user_id=user_id, title="Baker\nNight shift", raw_text="Bread")
        db.add(job)
        await db.flush()
        resume = Resume(
            user_id=user_id,
            job_id=job.id,
            filename="a.pdf",
            storage_path="a.pdf",
            file_hash="h",
            raw_text="Zofia Lis\nBaker\nzofia@example.com\n\nExperience\nBaked bread.",
        )
        db.add(resume)
        await db.flush()
        ev = Evaluation(
            user_id=user_id,
            job_id=job.id,
            resume_id=resume.id,
            total_score=0.5,
            tier="Partial",
            evidence_hash="e",
        )
        db.add(ev)
        await db.commit()
        return ev.id


async def test_only_an_approved_email_is_sent_and_only_once(
    async_client: AsyncClient, mailbox: list[str]
) -> None:
    user_id, auth = await _user()
    new = {"evaluation_id": await _candidate(user_id), "email_type": "rejection"}

    async def call(method: str, path: str, body: dict[str, str] | None = None) -> Response:
        return await async_client.request(method, f"/api/v1/emails/{path}", json=body, headers=auth)

    draft = (await call("POST", "", new)).json()
    assert (draft["status"], draft["recipient_email"]) == ("draft", "zofia@example.com")
    assert draft["subject"] == "Your application for Baker Night shift"
    assert "Dear Zofia Lis" in draft["body"]
    assert (await call("POST", "", new)).json()["id"] == draft["id"]  # no second draft
    email = draft["id"]

    assert (await call("POST", f"{email}/send")).status_code == 409
    assert (await call("POST", f"{email}/approve")).json()["status"] == "approved"

    # A change after approval needs a new approval.
    text = {"recipient_email": "zofia@example.com", "subject": "News", "body": "Hello"}
    assert (await call("PUT", email, text)).json()["status"] == "draft"
    assert (await call("POST", f"{email}/send")).status_code == 409
    header_trick = {**text, "subject": "News\nBcc: someone@example.com"}
    assert (await call("PUT", email, header_trick)).status_code == 422
    assert mailbox == []

    await call("POST", f"{email}/approve")
    assert (await call("POST", f"{email}/send")).json()["status"] == "sent"
    assert (await call("POST", f"{email}/send")).status_code == 409
    assert (await call("PUT", email, text)).status_code == 409
    assert (await call("DELETE", email)).status_code == 409
    assert len(mailbox) == 1
    assert "To: zofia@example.com" in mailbox[0] and "Hello" in mailbox[0]


async def test_limits_failures_and_sending_switched_off(
    async_client: AsyncClient, mailbox: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    user_id, auth = await _user()
    new = {"evaluation_id": await _candidate(user_id), "email_type": "hold_update"}

    async def approved() -> str:
        email = (await async_client.post("/api/v1/emails/", json=new, headers=auth)).json()["id"]
        await async_client.post(f"/api/v1/emails/{email}/approve", headers=auth)
        return f"/api/v1/emails/{email}/send"

    send = await approved()
    monkeypatch.setattr(settings, "DAILY_EMAIL_CAP", 0)
    assert (await async_client.post(send, headers=auth)).status_code == 429
    monkeypatch.setattr(settings, "DAILY_EMAIL_CAP", 5)
    port = settings.SMTP_PORT
    monkeypatch.setattr(settings, "SMTP_PORT", 1)
    failed = (await async_client.post(send, headers=auth)).json()
    assert failed["status"] == "failed" and "mail server" in failed["error_message"]
    monkeypatch.setattr(settings, "SMTP_PORT", port)
    assert (await async_client.post(send, headers=auth)).status_code == 409  # approve again first

    monkeypatch.setattr(settings, "SMTP_HOST", "")
    state = await async_client.get("/api/v1/emails/settings", headers=auth)
    assert state.json()["can_send"] is False
    assert mailbox == []


async def test_admin_manages_accounts(async_client: AsyncClient) -> None:
    admin_id, admin = await _user("admin", "admin@example.com")
    _, recruiter = await _user()
    new = {"email": "New@example.com", "password": PASSWORD, "full_name": "New"}
    assert (await async_client.get("/api/v1/users/", headers=recruiter)).status_code == 403
    assert (
        await async_client.post("/api/v1/users/", json=new, headers=recruiter)
    ).status_code == 403

    weak = await async_client.post(
        "/api/v1/users/", json={**new, "password": "password"}, headers=admin
    )
    assert weak.status_code == 400
    made = await async_client.post("/api/v1/users/", json=new, headers=admin)
    assert (made.status_code, made.json()["email"]) == (201, "new@example.com")
    assert "password" not in made.text
    assert (await async_client.post("/api/v1/users/", json=new, headers=admin)).status_code == 409

    login = {"email": "new@example.com", "password": PASSWORD}
    session = (await async_client.post("/api/v1/auth/login", json=login)).json()
    user = f"/api/v1/users/{made.json()['id']}"
    off = await async_client.put(user, json={"is_active": False}, headers=admin)
    assert off.json()["is_active"] is False
    refresh = {"refresh_token": session["refresh_token"]}
    assert (await async_client.post("/api/v1/auth/refresh", json=refresh)).status_code == 401
    assert (await async_client.post("/api/v1/auth/login", json=login)).status_code == 403

    # An admin cannot lock themselves out.
    own = await async_client.put(
        f"/api/v1/users/{admin_id}", json={"role": "recruiter"}, headers=admin
    )
    assert own.status_code == 400


async def test_changing_your_own_password(async_client: AsyncClient) -> None:
    _, auth = await _user()
    url = "/api/v1/users/me/password"
    wrong = {"current_password": "nope", "new_password": "Different123!"}
    assert (await async_client.post(url, json=wrong, headers=auth)).status_code == 400
    right = {**wrong, "current_password": PASSWORD}
    assert (await async_client.post(url, json=right, headers=auth)).status_code == 204
    login = {"email": "hr@example.com", "password": "Different123!"}
    assert (await async_client.post("/api/v1/auth/login", json=login)).status_code == 200
