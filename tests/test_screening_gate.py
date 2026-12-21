"""Tests for publication_type-aware branching in services.screening._screen_paper.

Covers: ai_generated behavior must stay untouched (regression guard), while
ai_coauthored borderline outcomes are kept (not deleted) and gated behind a
co-author endorsement instead.
"""
import secrets
from datetime import datetime

import pytest

from models.paper import Paper, PaperHumanAuthor
from models.stage_history import StageHistory
from models.submission_screening import SubmissionScreening
from models.user import User
from services.screening import _screen_paper


_orcid_counter = iter(range(1, 10_000))


def make_paper(db_session, **overrides):
    """Build a minimally valid Paper + one PaperHumanAuthor row.

    Defaults to publication_type="ai_generated", status="pending_screening".
    Callers override only publication_type and status per the task brief.
    """
    user = User(
        orcid_id=f"0000-0000-0000-{next(_orcid_counter):04d}",
        name="Primary Author",
        badge="new",
    )
    db_session.add(user)
    db_session.commit()

    defaults = dict(
        title="A Paper About Something",
        abstract="This paper investigates a research question using a described methodology.",
        submitter_email="author@example.com",
        status="pending_screening",
        publication_type="ai_generated",
    )
    defaults.update(overrides)

    paper = Paper(**defaults)
    db_session.add(paper)
    db_session.flush()

    db_session.add(PaperHumanAuthor(paper_id=paper.id, user_id=user.id, author_order=1))
    db_session.commit()
    db_session.refresh(paper)
    return paper


@pytest.fixture(autouse=True)
def _noop_emails(monkeypatch):
    """No real email code should run from these tests."""
    import services.email as email_module

    for name in (
        "send_screening_pass",
        "send_borderline_rejection",
        "send_borderline_strike",
        "send_hard_rejection",
        "send_coauthor_needs_endorsement",
        "send_stage_advance_notification",
    ):
        monkeypatch.setattr(email_module.email_service, name, lambda *a, **k: True)


@pytest.mark.asyncio
async def test_ai_generated_borderline_still_deletes_paper(db_session, monkeypatch):
    # regression guard — today's behavior for the existing category must be untouched
    paper = make_paper(db_session, publication_type="ai_generated", status="pending_screening")
    monkeypatch.setattr("services.screening._call_claude_sync", lambda *a: ("borderline", "high", None))
    await _screen_paper(paper.id, db_session)
    assert db_session.query(Paper).filter(Paper.id == paper.id).first() is None


@pytest.mark.asyncio
async def test_ai_coauthored_borderline_is_kept_and_needs_endorsement(db_session, monkeypatch):
    paper = make_paper(db_session, publication_type="ai_coauthored", status="pending_screening")
    monkeypatch.setattr("services.screening._call_claude_sync", lambda *a: ("borderline", "high", None))
    await _screen_paper(paper.id, db_session)
    db_session.refresh(paper)
    assert paper is not None and paper.review_stage == 1
    assert paper.coauthor_bypass_eligible is False
    screening = db_session.query(SubmissionScreening).filter(SubmissionScreening.paper_id == paper.id).first()
    assert screening is not None  # paper_id is set, unlike today's deleted-paper case


@pytest.mark.asyncio
async def test_ai_coauthored_pass_sets_eligible_true(db_session, monkeypatch):
    paper = make_paper(db_session, publication_type="ai_coauthored", status="pending_screening")
    monkeypatch.setattr("services.screening._call_claude_sync", lambda *a: ("pass", "high", None))
    await _screen_paper(paper.id, db_session)
    db_session.refresh(paper)
    assert paper.coauthor_bypass_eligible is True


@pytest.mark.asyncio
async def test_ai_coauthored_reject_is_unaffected(db_session, monkeypatch):
    paper = make_paper(db_session, publication_type="ai_coauthored", status="pending_screening")
    monkeypatch.setattr("services.screening._call_claude_sync", lambda *a: ("reject", "high", "spam"))
    await _screen_paper(paper.id, db_session)
    assert db_session.query(Paper).filter(Paper.id == paper.id).first() is None


@pytest.mark.asyncio
async def test_ai_coauthored_pass_bypasses_via_confirmed_coauthor(db_session, monkeypatch):
    """Composed path across Parts A/B/C7-8: a pass outcome plus a bronze-badge
    co-author who HAS confirmed their involvement should jump the paper
    straight to Stage 2 via the endorsement bypass, in one screening call."""
    paper = make_paper(db_session, publication_type="ai_coauthored", status="pending_screening")

    coauthor = User(
        orcid_id=f"0000-0000-0000-{next(_orcid_counter):04d}",
        name="Bronze Co-Author",
        badge="bronze",
    )
    db_session.add(coauthor)
    db_session.commit()
    db_session.add(PaperHumanAuthor(
        paper_id=paper.id,
        user_id=coauthor.id,
        author_order=2,
        coauthor_confirmed_at=datetime.utcnow(),
    ))
    db_session.commit()

    monkeypatch.setattr("services.screening._call_claude_sync", lambda *a: ("pass", "high", None))
    await _screen_paper(paper.id, db_session)
    db_session.refresh(paper)
    assert paper.review_stage == 2

    history = (
        db_session.query(StageHistory)
        .filter(StageHistory.paper_id == paper.id)
        .order_by(StageHistory.id.desc())
        .first()
    )
    assert history.trigger_type == "coauthor_endorsement"
