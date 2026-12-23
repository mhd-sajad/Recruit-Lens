#!/usr/bin/env python3
"""Fill an empty workspace with two example jobs and invented candidates.

python scripts/seed_demo_workspace.py --email you@example.com

The account must exist already. Results come from the same code that checks real resumes.
"""

import argparse
import asyncio
import hashlib
import io
import sys
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from sqlalchemy import select  # noqa: E402

from app.core.jd_requirements import extract_job_requirements  # noqa: E402
from app.core.storage import get_storage_backend  # noqa: E402
from app.db.models import BackgroundTask, Job, Resume, User  # noqa: E402
from app.db.session import AsyncSessionLocal, migrate_db  # noqa: E402
from app.worker.tasks import process_batch_ingestion  # noqa: E402

BACKEND_JOB = """We are looking for a Backend Engineer to look after our payment services.

Requirements:
- 5+ years of experience in software development
- Python and PostgreSQL
- Docker
- AWS or Google Cloud
- Bachelor's degree in Computer Science or a related field

Nice to have:
- Kubernetes
- Redis
"""
SUPPORT_JOB = """We are looking for a Customer Support Specialist for our online shop.

Requirements:
- 2+ years of experience in customer service
- Customer Service
- Zendesk or Salesforce
- Microsoft Excel

Nice to have:
- Spanish
"""


def _resume(name: str, summary: str, work: str, study: str, skills: str) -> str:
    email = name.lower().replace(" ", ".") + "@example.com"
    return (
        f"{name}\n{email} | +1 (555) 010-0{len(name):03d}\n\nSUMMARY\n{summary}\n\n"
        f"EXPERIENCE\n{work}\n\nEDUCATION\n{study}\n\nSKILLS\n{skills}\n"
    )


BACKEND = [
    _resume(
        "Nora Lindqvist",
        "Backend engineer with a focus on payments and reliable services.",
        "Senior Backend Engineer at Harbour Pay (Mar 2019 - Dec 2024)\n"
        "- Built card payment services in Python, used by 300 shops.\n"
        "- Cut PostgreSQL query times by 40% with better indexes.\n"
        "- Moved 12 services to Docker on AWS and wrote the runbooks.\n"
        "Backend Developer at Milk Street Software (Jun 2016 - Feb 2019)\n"
        "- Wrote Python APIs for a booking system with Redis caching.",
        "Bachelor of Science in Computer Science, Eastfield University, 2016",
        "Python, PostgreSQL, Docker, AWS, Redis, Git",
    ),
    _resume(
        "Daniel Okoro",
        "Software developer who likes data heavy products.",
        "Software Engineer at Tally Works (Jan 2021 - Dec 2024)\n"
        "- Wrote Python services that import 2 million invoices a month.\n"
        "- Kept the PostgreSQL schema and migrations for three teams.\n"
        "- No experience with Docker yet, deployments were handled by operations.",
        "Master of Science in Information Systems, Northgate University, 2020",
        "Python, PostgreSQL, SQL, Git",
    ),
    _resume(
        "Priya Raman",
        "Full stack developer moving towards backend work.",
        "Web Developer at Copper Lane Studio (Feb 2022 - Dec 2024)\n"
        "- Built shop pages in React and JavaScript for 20 clients.\n"
        "- Added a small Python service for newsletter sign-ups.",
        "Associate Degree in Web Development, Riverside College, 2021",
        "JavaScript, React, HTML, CSS, Python",
    ),
    _resume(
        "Tom Berger",
        "Chef with ten years in busy kitchens.",
        "Head Chef at The Blue Door (Apr 2015 - Dec 2024)\n"
        "- Led a kitchen team of 9 people and planned the seasonal menu.\n"
        "- Kept food costs under 28% for five years.",
        "Certificate in Culinary Arts, City Kitchen School, 2014",
        "Menu planning, food safety, team scheduling",
    ),
]
SUPPORT = [
    _resume(
        "Lucia Fernandez",
        "Customer support specialist who speaks English and Spanish.",
        "Customer Support Agent at Parcel Point (May 2020 - Dec 2024)\n"
        "- Answered about 60 customer questions a day in Zendesk.\n"
        "- Tracked refund reasons in Microsoft Excel and shared a weekly report.",
        "Bachelor of Arts in Communication, Lakeside University, 2019",
        "Customer Service, Zendesk, Microsoft Excel, Spanish",
    ),
    _resume(
        "Marcus Hale",
        "Shop assistant looking for a first support role.",
        "Sales Assistant at Greenleaf Books (Aug 2023 - Dec 2024)\n"
        "- Helped customers in the shop and handled returns.",
        "High School Diploma, 2022",
        "Customer Service, cash handling",
    ),
]


def _word_file(text: str) -> bytes:
    """The smallest Word file that holds this text."""
    lines = "".join(
        f'<w:p><w:r><w:t xml:space="preserve">{escape(line)}</w:t></w:r></w:p>'
        for line in text.split("\n")
    )
    ns = "http://schemas.openxmlformats.org"
    main = "application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(
            "[Content_Types].xml",
            f'<Types xmlns="{ns}/package/2006/content-types"><Default Extension="rels" '
            'ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            f'<Override PartName="/word/document.xml" ContentType="{main}"/></Types>',
        )
        z.writestr(
            "_rels/.rels",
            f'<Relationships xmlns="{ns}/package/2006/relationships"><Relationship Id="r1" '
            f'Type="{ns}/officeDocument/2006/relationships/officeDocument" '
            'Target="word/document.xml"/></Relationships>',
        )
        z.writestr(
            "word/document.xml",
            f'<w:document xmlns:w="{ns}/wordprocessingml/2006/main"><w:body>{lines}</w:body>'
            "</w:document>",
        )
    return out.getvalue()


async def seed(email: str) -> None:
    await migrate_db()
    storage = get_storage_backend()
    tasks = []
    async with AsyncSessionLocal() as db:
        user = await db.scalar(select(User).where(User.email == email.lower()))
        if user is None:
            sys.exit(f"No account '{email}'. Create it first with scripts/create_user.py")
        if await db.scalar(select(Job.id).where(Job.user_id == user.id).limit(1)):
            sys.exit("This account already has jobs. Nothing was added.")
        for title, department, text, resumes in (
            ("Backend Engineer (example)", "Engineering", BACKEND_JOB, BACKEND),
            ("Customer Support Specialist (example)", "Support", SUPPORT_JOB, SUPPORT),
        ):
            job = Job(
                user_id=user.id,
                title=title,
                department=department,
                status="active",
                raw_text=text,
                requirements_json=extract_job_requirements(text, title=title).model_dump(),
                weights_json={},
            )
            db.add(job)
            await db.flush()
            for resume in resumes:
                data = _word_file(resume)
                digest = hashlib.sha256(data).hexdigest()
                db.add(
                    Resume(
                        user_id=user.id,
                        job_id=job.id,
                        filename=resume.split("\n", 1)[0].replace(" ", "_") + ".docx",
                        storage_path=await storage.save_file(f"{job.id}/{digest}.docx", data),
                        file_hash=digest,
                        status="pending",
                    )
                )
            task = BackgroundTask(
                user_id=user.id,
                task_type="batch_ingestion",
                status="pending",
                payload_json={"job_id": job.id},
                result_json={},
            )
            db.add(task)
            tasks.append(task)
        await db.commit()
        ids = [t.id for t in tasks]
    for task_id in ids:
        await process_batch_ingestion(task_id)
    print(f"Added 2 example jobs and {len(BACKEND) + len(SUPPORT)} invented candidates.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--email", required=True)
    asyncio.run(seed(parser.parse_args().email))
