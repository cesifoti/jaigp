"""Task 13: borderline-streak fix, deferred co-author requests, desk-reject copy."""
import json
from datetime import datetime, timedelta

import pytest

from models.notification import Notification
from models.paper import Paper, PaperHumanAuthor
from models.submission_screening import SubmissionScreening
from models.user import User
from services.screening import _screen_paper
from tests.test_screening_gate import make_paper, _orcid_counter
from tests.test_submit_validation import _make_user, post_submit


@pytest.fixture(autouse=True)
def _noop_emails(monkeypatch):
    import services.email as email_module
    for name in (
        "send_screening_pass", "send_borderline_rejection", "send_borderline_strike",
        "send_hard_rejection", "send_coauthor_needs_endorsement",
        "send_stage_advance_notification", "send_coauthor_confirmation_request",
    ):
        monkeypatch.setattr(email_module.email_service, name, lambda *a, **k: True)


def _add_coauthor(db, paper, order, email=None, confirmed=False):
    u = User(orcid_id=f"0000-0000-0000-{next(_orcid_counter):04d}", name=f"Co {order}",
             badge="new", email=email)
    db.add(u)
    db.commit()
    db.add(PaperHumanAuthor(paper_id=paper.id, user_id=u.id, author_order=order,
                            coauthor_confirmed_at=datetime.utcnow() if confirmed else None))
    db.commit()
    return u


# ---- Fix 1 ----
@pytest.mark.asyncio
async def test_kept_coauthored_borderlines_do_not_feed_streak(db_session, monkeypatch):
    monkeypatch.setattr("services.screening._call_claude_sync", lambda *a: ("borderline", "high", None))
    p1 = make_paper(db_session, publication_type="ai_coauthored")
    await _screen_paper(p1.id, db_session)
    uid = db_session.query(PaperHumanAuthor).filter_by(paper_id=p1.id, author_order=1).first().user_id
    for _ in range(2):
        p = Paper(title="x", abstract="y", submitter_email="a@b.c", status="pending_screening",
                  publication_type="ai_coauthored")
        db_session.add(p); db_session.flush()
        db_session.add(PaperHumanAuthor(paper_id=p.id, user_id=uid, author_order=1))
        db_session.commit()
        await _screen_paper(p.id, db_session)
    p = Paper(title="x", abstract="y", submitter_email="a@b.c", status="pending_screening",
              publication_type="ai_generated")
    db_session.add(p); db_session.flush()
    db_session.add(PaperHumanAuthor(paper_id=p.id, user_id=uid, author_order=1))
    db_session.commit()
    await _screen_paper(p.id, db_session)
    last = db_session.query(SubmissionScreening).order_by(SubmissionScreening.id.desc()).first()
    assert last.outcome == "borderline"
    assert last.triggered_strike is False
    assert last.cooldown_until is None


@pytest.mark.asyncio
async def test_plain_ai_generated_streak_still_strikes(db_session, monkeypatch):
    monkeypatch.setattr("services.screening._call_claude_sync", lambda *a: ("borderline", "high", None))
    p1 = make_paper(db_session)
    await _screen_paper(p1.id, db_session)
    uid = db_session.query(SubmissionScreening).first().user_id
    struck = False
    for _ in range(4):
        p = Paper(title="x", abstract="y", submitter_email="a@b.c", status="pending_screening",
                  publication_type="ai_generated")
        db_session.add(p); db_session.flush()
        db_session.add(PaperHumanAuthor(paper_id=p.id, user_id=uid, author_order=1))
        db_session.commit()
        await _screen_paper(p.id, db_session)
        last = db_session.query(SubmissionScreening).order_by(SubmissionScreening.id.desc()).first()
        struck = struck or last.triggered_strike
    assert struck


# ---- Fix 2 ----
def test_submit_sends_no_confirmation_request(client, db_session, monkeypatch):
    user = _make_user(db_session)
    co = User(orcid_id="0000-0000-0000-9999", name="Co", badge="bronze", email="co@example.com")
    db_session.add(co); db_session.commit()
    sent = []
    import services.email as email_module
    monkeypatch.setattr(email_module.email_service, "send_coauthor_confirmation_request",
                        lambda *a, **k: sent.append(1) or True)
    resp = post_submit(
        client, monkeypatch, user.id, publication_type="ai_coauthored",
        coauthor_responsibility_accepted=True,
        human_authors=json.dumps([{"is_self": True}, {"orcid_id": "0000-0000-0000-9999", "name": "Co"}]),
    )
    assert resp.status_code == 200
    assert sent == []
    assert db_session.query(Notification).filter_by(notification_type="coauthor_confirmation_needed").count() == 0


@pytest.mark.asyncio
async def test_screening_pass_notifies_unconfirmed_coauthors_capped(db_session, monkeypatch):
    paper = make_paper(db_session, publication_type="ai_coauthored")
    cos = [_add_coauthor(db_session, paper, i + 2, email=f"c{i}@x.org") for i in range(12)]
    confirmed = _add_coauthor(db_session, paper, 20, email="ok@x.org", confirmed=True)
    sent = []
    import services.email as email_module
    monkeypatch.setattr(email_module.email_service, "send_coauthor_confirmation_request",
                        lambda *a, **k: sent.append(k.get("to_email") or a[0]) or True)
    monkeypatch.setattr("services.screening._call_claude_sync", lambda *a: ("pass", "high", None))
    await _screen_paper(paper.id, db_session)
    notes = db_session.query(Notification).filter_by(notification_type="coauthor_confirmation_needed").all()
    ids = {n.user_id for n in notes}
    assert ids == {c.id for c in cos[:10]}
    assert len(sent) == 10
    assert confirmed.id not in ids
    submitter = db_session.query(PaperHumanAuthor).filter_by(paper_id=paper.id, author_order=1).first().user_id
    assert submitter not in ids


@pytest.mark.asyncio
async def test_screening_kept_borderline_notifies_coauthor(db_session, monkeypatch):
    paper = make_paper(db_session, publication_type="ai_coauthored")
    co = _add_coauthor(db_session, paper, 2, email=None)
    monkeypatch.setattr("services.screening._call_claude_sync", lambda *a: ("borderline", "high", None))
    await _screen_paper(paper.id, db_session)
    assert db_session.query(Notification).filter_by(
        notification_type="coauthor_confirmation_needed", user_id=co.id).count() == 1


@pytest.mark.asyncio
async def test_ai_generated_pass_sends_no_requests(db_session, monkeypatch):
    paper = make_paper(db_session)
    _add_coauthor(db_session, paper, 2, email="a@b.c")
    monkeypatch.setattr("services.screening._call_claude_sync", lambda *a: ("pass", "high", None))
    await _screen_paper(paper.id, db_session)
    assert db_session.query(Notification).count() == 0


def _capture(monkeypatch):
    import services.email as email_module
    out = {}
    def fake(self, to, subject, text, html):
        out.update(subject=subject, text=text, html=html)
        return True
    svc = email_module.EmailService()  # fresh instance: autouse stubs sit on the shared one
    monkeypatch.setattr(svc, "_send_email", lambda *a: fake(svc, *a))
    return svc, out


def test_confirmation_request_escapes_title(monkeypatch):
    svc, out = _capture(monkeypatch)
    svc.send_coauthor_confirmation_request("a@b.c", "<script>x</script>", "/paper/1")
    assert "&lt;script&gt;" in out["html"] and "<script>" not in out["html"]
    assert "<script>" in out["text"]


def test_needs_endorsement_escapes_title(monkeypatch):
    svc, out = _capture(monkeypatch)
    svc.send_coauthor_needs_endorsement("a@b.c", "<script>x</script>", "/paper/1")
    assert "&lt;script&gt;" in out["html"] and "<script>" not in out["html"]


# ---- Fix 3 ----
@pytest.mark.parametrize("outcome", ["desk_rejected", "exhausted"])
def test_revision_scored_stage1_copy(monkeypatch, outcome):
    svc, out = _capture(monkeypatch)
    svc.send_revision_scored("a@b.c", "T", 1, outcome, current_stage=1)
    for body in (out["text"], out["html"]):
        assert "Stage 1" in body and "new community endorsement" in body
        assert "automated AI review system" in body
    assert "Stage 2" not in out["text"]


@pytest.mark.parametrize("outcome", ["desk_rejected", "exhausted"])
def test_revision_scored_stage2_copy(monkeypatch, outcome):
    svc, out = _capture(monkeypatch)
    svc.send_revision_scored("a@b.c", "T", 1, outcome, current_stage=2)
    for body in (out["text"], out["html"]):
        assert "Stage 2" in body and "new endorsement" not in body
        assert "confirmed co-author" in body
