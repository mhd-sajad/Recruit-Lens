"""The recruiter's saved requirements are what gets scored, and only usable files get in."""

import io
import zipfile
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

from httpx import ASGITransport, AsyncClient
from reportlab.pdfgen import canvas
from sqlalchemy import select
from starlette.applications import Starlette
from starlette.routing import Mount

from app.auth.security import create_access_token, hash_password
from app.core.docx_text import extract_docx_text
from app.core.pdf_parser import parse_resume
from app.db.models import Evaluation, User
from app.db.session import AsyncSessionLocal
from app.main import FrontendFiles

W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
MC = 'xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006"'
LINES = [
    "Priya Raman",
    "priya@example.com",
    "SKILLS",
    "Python, Excel, Terraform",
    "EXPERIENCE",
    "Senior Python Developer, Acme Ltd, Jan 2018 - Dec 2023",
    "Built billing services in Python and managed cloud servers with Terraform.",
    "EDUCATION",
    "Bachelor of Science in Computer Science, 2017",
]


def make_docx(lines: list[str], extra: str = "", header: str = "") -> bytes:
    def paragraphs(items: list[str]) -> str:
        return "".join(f"<w:p><w:r><w:t>{i}</w:t></w:r></w:p>" for i in items)

    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as z:
        body = paragraphs(lines) + extra
        z.writestr(
            "word/document.xml", f"<w:document {W} {MC}><w:body>{body}</w:body></w:document>"
        )
        if header:
            z.writestr("word/header1.xml", f"<w:hdr {W}>{paragraphs([header])}</w:hdr>")
    return data.getvalue()


def make_pdf(lines: list[str]) -> bytes:
    data = io.BytesIO()
    page = canvas.Canvas(data)
    for i, line in enumerate(lines):
        page.drawString(60, 780 - 18 * i, line)
    page.showPage()
    page.save()
    return data.getvalue()


async def login() -> dict[str, str]:
    async with AsyncSessionLocal() as db:
        user = User(email="req@lens.local", hashed_password=hash_password("Password123!"))
        user.role = "recruiter"
        db.add(user)
        await db.commit()
        token = create_access_token({"sub": user.id, "role": user.role})
    return {"Authorization": f"Bearer {token}"}


def upload(*files: tuple[str, bytes]) -> dict[str, Any]:
    return {"files": [("files", (name, data, "application/octet-stream")) for name, data in files]}


def test_word_text_includes_header_tables_and_text_boxes_once(tmp_path: Path) -> None:
    table = "<w:tbl><w:tr><w:tc><w:p><w:r><w:t>In a table</w:t></w:r></w:p></w:tc></w:tr></w:tbl>"
    box = "<w:p><w:r><w:t>In a box</w:t></w:r></w:p>"
    boxes = f"<mc:AlternateContent><mc:Choice>{box}</mc:Choice><mc:Fallback>{box}</mc:Fallback></mc:AlternateContent>"
    path = tmp_path / "cv.docx"
    path.write_bytes(make_docx(["Body"], table + boxes, header="Priya Raman"))
    assert [t for t in extract_docx_text(path).split("\n") if t] == [
        "Priya Raman",
        "Body",
        "In a table",
        "In a box",
    ]


def test_word_and_pdf_versions_read_the_same(tmp_path: Path) -> None:
    (tmp_path / "cv.docx").write_bytes(make_docx(LINES))
    (tmp_path / "cv.pdf").write_bytes(make_pdf(LINES))
    word, pdf = parse_resume(tmp_path / "cv.docx"), parse_resume(tmp_path / "cv.pdf")
    assert word.is_resume and pdf.is_resume
    assert word.pii.name == pdf.pii.name == "Priya Raman"
    assert word.sections == pdf.sections


async def test_saved_requirements_are_the_ones_scored(
    async_client: AsyncClient, run_queue: Callable[[], Awaitable[None]]
) -> None:
    auth = await login()
    text = "Requirements:\n- Java and Kubernetes\n- 9 years of experience\n- PhD required"
    edited = {
        "must_have_skills": ["Python", "AWS or Terraform"],
        "nice_to_have_skills": ["Excel"],
        "min_years_experience": 4,
        "min_education_rank": 2,
    }
    created = await async_client.post(
        "/api/v1/jobs/",
        headers=auth,
        json={"title": "Python Developer", "raw_text": text, "requirements": edited},
    )
    assert created.status_code == 201
    job = created.json()
    assert job["requirements_json"]["must_have_skills"] == ["Python", "AWS or Terraform"]

    # New text does not throw away the correction.
    updated = await async_client.put(
        f"/api/v1/jobs/{job['id']}", headers=auth, json={"raw_text": text + "\n- Rust"}
    )
    assert updated.json()["requirements_json"]["must_have_skills"] == ["Python", "AWS or Terraform"]

    docx = make_docx(LINES)
    done = await async_client.post(
        f"/api/v1/resumes/upload/{job['id']}", headers=auth, **upload(("cv.docx", docx))
    )
    assert done.status_code == 202
    await run_queue()
    async with AsyncSessionLocal() as db:
        evaluation = (await db.scalars(select(Evaluation))).one()
    found = {r["name"]: r["status"] for r in evaluation.breakdown_json["requirements"]}
    assert list(found) == [
        "Python",
        "AWS or Terraform",
        "Excel",
        "4+ years of experience",
        "Bachelor's degree or higher",
    ]
    assert found["Python"] == found["AWS or Terraform"] == found["Excel"] == "met"


async def test_unusable_and_repeated_files_are_reported(
    async_client: AsyncClient, run_queue: Callable[[], Awaitable[None]]
) -> None:
    auth = await login()
    job = await async_client.post(
        "/api/v1/jobs/",
        headers=auth,
        json={"title": "Python Developer", "raw_text": "Requirements:\n- Python and Excel"},
    )
    url = f"/api/v1/resumes/upload/{job.json()['id']}"
    docx = make_docx(LINES)
    res = await async_client.post(
        url,
        headers=auth,
        **upload(
            ("one.docx", docx),
            ("copy.docx", docx),
            ("photo.png", b"x"),
            ("fake.docx", b"hello"),
            ("same person.pdf", make_pdf(LINES)),
            ("scan.pdf", make_pdf([])),
        ),
    )
    assert res.json()["resume_count"] == 3
    assert {s["filename"]: s["reason"] for s in res.json()["skipped"]} == {
        "copy.docx": "This file is already in this job",
        "photo.png": "Only PDF and Word (.docx) files work",
        "fake.docx": "Not a valid Word document",
    }
    again = await async_client.post(url, headers=auth, **upload(("again.docx", docx)))
    await run_queue()
    assert again.status_code == 400 and "already in this job" in again.json()["detail"]

    listed = await async_client.get(
        f"/api/v1/resumes/job/{job.json()['id']}", headers=auth, params={"is_blind": False}
    )
    by_name = {r["filename"]: r for r in listed.json()}
    assert by_name["one.docx"]["warnings"] == []
    assert "same email" in by_name["same person.pdf"]["warnings"][0]
    assert "scan" in by_name["scan.pdf"]["warnings"][0]

    file = await async_client.get(by_name["same person.pdf"]["signed_url"])
    assert file.headers["content-type"] == "application/pdf"
    assert "same%20person.pdf" in file.headers["content-disposition"]


async def test_page_addresses_open_the_app_but_api_mistakes_do_not(tmp_path: Path) -> None:
    (tmp_path / "index.html").write_text("the app")
    site = Starlette(routes=[Mount("/", FrontendFiles(directory=tmp_path, html=True))])
    async with AsyncClient(transport=ASGITransport(app=site), base_url="http://test") as client:
        assert (await client.get("/jobs/123/candidates")).text == "the app"
        assert (await client.get("/api/v1/nothing")).status_code == 404
        assert (await client.get("/assets/old.js")).status_code == 404
