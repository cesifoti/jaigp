"""Tests for submission-time validation of publication_type and the
co-author responsibility statement (POST /submit)."""
import json

from fpdf import FPDF

from models.paper import Paper
from models.user import User


def _minimal_pdf_bytes() -> bytes:
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=12)
    pdf.cell(0, 10, "Test")
    return bytes(pdf.output())


def _make_user(db_session, orcid_id="0000-0000-0000-0001"):
    user = User(orcid_id=orcid_id, name="Test User", badge="bronze")
    db_session.add(user)
    db_session.commit()
    return user


def post_submit(client, monkeypatch, user_id, **overrides):
    """POST to /submit as an authenticated user with a minimal valid payload.

    Overrides only the fields each test cares about.
    """
    monkeypatch.setattr("routes.submit.require_auth", lambda request: {"id": user_id})

    data = {
        "title": "A Test Paper",
        "abstract": "This is a test abstract.",
        "submitter_email": "test@example.com",
        "human_authors": json.dumps([{"is_self": True}]),
        "ai_authors": json.dumps([{"name": "Test AI", "version": "1.0", "role": "drafting"}]),
        "categories": json.dumps([{"path": "Computer Science", "leaf": "Computer Science"}]),
    }
    data.update(overrides)

    files = {"pdf_file": ("test.pdf", _minimal_pdf_bytes(), "application/pdf")}

    return client.post("/submit", data=data, files=files)


def test_rejects_invalid_publication_type(client, db_session, monkeypatch):
    user = _make_user(db_session)
    resp = post_submit(client, monkeypatch, user.id, publication_type="not_a_real_type")
    assert resp.status_code == 400


def test_ai_coauthored_requires_responsibility_checkbox(client, db_session, monkeypatch):
    user = _make_user(db_session)
    resp = post_submit(
        client,
        monkeypatch,
        user.id,
        publication_type="ai_coauthored",
        coauthor_responsibility_accepted=False,
    )
    assert resp.status_code == 400
    assert db_session.query(Paper).count() == 0


def test_ai_coauthored_sets_timestamp_when_accepted(client, db_session, monkeypatch):
    user = _make_user(db_session)
    resp = post_submit(
        client,
        monkeypatch,
        user.id,
        publication_type="ai_coauthored",
        coauthor_responsibility_accepted=True,
    )
    assert resp.status_code == 200
    paper = db_session.query(Paper).order_by(Paper.id.desc()).first()
    assert paper is not None
    assert paper.coauthor_responsibility_accepted_at is not None


def test_ai_generated_never_sets_timestamp(client, db_session, monkeypatch):
    user = _make_user(db_session)
    resp = post_submit(
        client,
        monkeypatch,
        user.id,
        publication_type="ai_generated",
        coauthor_responsibility_accepted=True,
    )
    assert resp.status_code == 200
    paper = db_session.query(Paper).order_by(Paper.id.desc()).first()
    assert paper is not None
    assert paper.coauthor_responsibility_accepted_at is None


def test_daily_cap_is_independent_per_type(client, db_session, monkeypatch):
    from datetime import datetime
    from models.paper import PaperHumanAuthor

    user = _make_user(db_session)

    for _ in range(3):
        paper = Paper(
            title="Seed paper",
            abstract="Seed abstract",
            current_version=1,
            submission_date=datetime.utcnow(),
            published_date=datetime.utcnow(),
            status="published",
            review_stage=5,  # accepted, so it doesn't count against the concurrent-submission gate
            submitter_email="test@example.com",
            verification_token=None,
            publication_type="ai_generated",
        )
        db_session.add(paper)
        db_session.flush()
        db_session.add(PaperHumanAuthor(paper_id=paper.id, user_id=user.id, author_order=1))
    db_session.commit()

    resp = post_submit(
        client,
        monkeypatch,
        user.id,
        publication_type="ai_coauthored",
        coauthor_responsibility_accepted=True,
    )
    assert resp.status_code != 429
    assert resp.status_code == 200
