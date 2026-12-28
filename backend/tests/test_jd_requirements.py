"""Unit tests for Job Description Requirements Extractor."""

import pytest

from app.core.jd_requirements import (
    JobRequirements,
    extract_education_requirement,
    extract_job_requirements,
    extract_years_of_experience,
    segment_jd_sections,
)


def test_segment_jd_sections() -> None:
    jd = """
    About the Company:
    We are a leading cloud software provider.

    Basic Qualifications:
    - 5+ years of Python backend development.
    - Solid knowledge of PostgreSQL and Docker.

    Preferred Qualifications:
    - Experience with Kubernetes and Terraform is a plus.
    - Familiarity with AWS.
    """
    sections = segment_jd_sections(jd)
    assert "must_have" in sections
    assert "nice_to_have" in sections
    assert "Python" in sections["must_have"]
    assert "Kubernetes" in sections["nice_to_have"]


def test_extract_years_of_experience() -> None:
    min_yrs, max_yrs = extract_years_of_experience("Requires 5+ years of software experience.")
    assert min_yrs == 5.0
    assert max_yrs is None

    min_yrs2, max_yrs2 = extract_years_of_experience("Must have 3 to 5 years of data engineering.")
    assert min_yrs2 == 3.0
    assert max_yrs2 == 5.0

    min_yrs3, _ = extract_years_of_experience("At least 7 years in tech leadership.")
    assert min_yrs3 == 7.0


def test_extract_education_requirement() -> None:
    rank, name = extract_education_requirement("Bachelor's degree in Computer Science required.")
    assert rank == 2
    assert name == "Bachelor"

    # A preference is not a requirement.
    assert extract_education_requirement("Master's or Ph.D. preferred.") == (0, None)


def test_extract_job_requirements_end_to_end() -> None:
    jd_text = """
    Senior Python Developer
    Location: Remote

    Requirements:
    - Bachelor's degree in Computer Science or related field.
    - 4+ years of professional software development experience.
    - Strong proficiency in Python and FastAPI.
    - Hands-on experience with Docker.

    Nice to have:
    - Experience with Kubernetes.
    - Familiarity with GraphQL is a plus.
    """
    reqs = extract_job_requirements(jd_text, job_id="job_001", title="Senior Python Developer")

    assert isinstance(reqs, JobRequirements)
    assert reqs.job_id == "job_001"
    assert reqs.min_years_experience == 4.0
    assert reqs.min_education_rank == 2
    assert reqs.min_education_name == "Bachelor"

    # Skills check
    assert "Python" in reqs.must_have_skills
    assert "FastAPI" in reqs.must_have_skills
    assert "Docker" in reqs.must_have_skills

    assert "Kubernetes" in reqs.nice_to_have_skills
    assert "GraphQL" in reqs.nice_to_have_skills


@pytest.mark.parametrize(
    ("text", "years", "rank"),
    [
        ("You will be part of a team as an engineer. Ms. Rao leads it.", 0, 0),
        ("We are a company with 25 years of history.", 0, 0),
        ("Our company has 12 years of experience in retail.", 0, 0),
        ("Applicants must be 18 years old.", 0, 0),
        ("Scrum Master certification and master data skills.", 0, 0),
        ("MS Office and MS Excel required. Based in Boston, MA", 0, 0),
        ("No degree required.", 0, 0),
        ("Bachelor's or Master's degree in Computer Science", 0, 2),
        ("Bachelor's degree required, Master's preferred", 0, 2),
        ("B.E./B.Tech in any stream", 0, 2),
        ("BS/MS in Computer Science", 0, 2),
        ("BE or MCA with 3-5 years experience", 3, 2),
        ("Minimum of five years of experience", 5, 0),
        ("Three (3) years experience in sales", 3, 0),
        ("5+ years of software experience and 3 years of Python experience", 5, 0),
        ("8 years of experience is a plus", 0, 0),
        ("PhD in Statistics is required", 0, 4),
    ],
)
def test_only_real_requirements_are_read(text: str, years: float, rank: int) -> None:
    reqs = extract_job_requirements(text)
    assert (reqs.min_years_experience, reqs.min_education_rank) == (years, rank)


def test_skills_come_from_the_right_place() -> None:
    reqs = extract_job_requirements(
        """About us:
        Our customers run SAP and Salesforce.

        Requirements:
        - Python and PostgreSQL
        - AWS, Azure or GCP
        - Terraform is a plus
        - Java is not required

        Benefits:
        - Docker themed socks
        """
    )
    assert reqs.must_have_skills[:2] == ["Python", "PostgreSQL"]
    assert len(reqs.must_have_skills) == 3 and reqs.must_have_skills[2].count(" or ") == 2
    assert reqs.nice_to_have_skills == ["Terraform"]


def test_ordinary_words_and_application_text_are_not_skills() -> None:
    text = """Requirements:
- You excel in a busy team and support the rest of the office
- Experience with REST and Excel
- Apply through LinkedIn. We take part in E-Verify.
"""
    assert set(extract_job_requirements(text).must_have_skills) == {
        "RESTful APIs",
        "Microsoft Excel",
    }


def test_frameworks_joined_by_or_are_one_choice() -> None:
    found = extract_job_requirements(
        "Requirements:\n- Frameworks such as PyTorch, TensorFlow, Keras, or Scikit-learn"
    )
    assert found.must_have_skills == ["PyTorch or TensorFlow or Keras or Scikit-learn"]
