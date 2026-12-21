"""Tests for the AI Co-Authored endorsement bypass:
StageTransitionService.advance_to_endorsed_via_coauthorship and its use in
the Stage 1 reevaluation sweep.
"""
import secrets
from datetime import datetime

import pytest

import config
from models.paper import Paper, PaperHumanAuthor
from models.stage_history import StageHistory
from models.user import User
from services.redis_session import RedisSessionBackend
from services.stage_transition import stage_transition_service


_orcid_counter = iter(range(1, 10_000))


def make_ai_coauthored_paper(
    db_session, review_stage, coauthor_bypass_eligible, coauthor_badge, coauthor_confirmed=True
):
    """Create an ai_coauthored Paper at the given review_stage, with one
    human co-author carrying the given badge.

    Sets status="published" (not just review_stage) because
    reevaluate_stage1_endorsements filters on both.

    coauthor_confirmed defaults to True: these tests exercise the badge/
    eligibility gating, not the co-author confirmation requirement itself.
    """
    user = User(
        orcid_id=f"0000-0000-0000-{next(_orcid_counter):04d}",
        name="Co-Author",
        badge=coauthor_badge,
    )
    db_session.add(user)
    db_session.commit()

    paper = Paper(
        title="An AI Co-Authored Paper",
        abstract="Abstract text.",
        submitter_email="test@example.com",
        status="published",
        review_stage=review_stage,
        publication_type="ai_coauthored",
        coauthor_bypass_eligible=coauthor_bypass_eligible,
    )
    db_session.add(paper)
    db_session.flush()

    db_session.add(PaperHumanAuthor(
        paper_id=paper.id,
        user_id=user.id,
        author_order=1,
        coauthor_confirmed_at=datetime.utcnow() if coauthor_confirmed else None,
    ))
    db_session.commit()
    db_session.refresh(paper)
    return paper


def post_as_user(client, user_id, path):
    """POST to `path` authenticated as user_id, by faking the Redis-backed
    session store (services.redis_session reads redis_client/check_redis_connection
    as module-level names, so they must be patched there, not in services.cache).
    """
    fake_store = {}

    class FakeRedis:
        def get(self, key):
            return fake_store.get(key)

        def setex(self, key, ttl, value):
            fake_store[key] = value

        def delete(self, key):
            fake_store.pop(key, None)

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr("services.redis_session.redis_client", FakeRedis())
        mp.setattr("services.redis_session.check_redis_connection", lambda: True)

        session_id = secrets.token_urlsafe(16)
        RedisSessionBackend(session_id).set({"user": {"id": user_id}})
        client.cookies.set(config.SESSION_COOKIE_NAME, session_id)

        return client.post(path)


def test_bypass_advances_eligible_paper_with_bronze_coauthor(db_session):
    paper = make_ai_coauthored_paper(
        db_session, review_stage=1, coauthor_bypass_eligible=True, coauthor_badge="bronze"
    )
    assert stage_transition_service.advance_to_endorsed_via_coauthorship(paper.id, db_session) is True
    db_session.refresh(paper)
    assert paper.review_stage == 2
    history = (
        db_session.query(StageHistory)
        .filter(StageHistory.paper_id == paper.id)
        .order_by(StageHistory.id.desc())
        .first()
    )
    assert history.trigger_type == "coauthor_endorsement"


def test_bypass_blocked_when_not_eligible(db_session):
    paper = make_ai_coauthored_paper(
        db_session, review_stage=1, coauthor_bypass_eligible=False, coauthor_badge="bronze"
    )
    assert stage_transition_service.advance_to_endorsed_via_coauthorship(paper.id, db_session) is False
    db_session.refresh(paper)
    assert paper.review_stage == 1


def test_bypass_blocked_when_no_qualifying_badge(db_session):
    paper = make_ai_coauthored_paper(
        db_session, review_stage=1, coauthor_bypass_eligible=True, coauthor_badge="copper"
    )
    assert stage_transition_service.advance_to_endorsed_via_coauthorship(paper.id, db_session) is False


def test_reevaluate_sweep_catches_late_badge_upgrade(db_session):
    paper = make_ai_coauthored_paper(
        db_session, review_stage=1, coauthor_bypass_eligible=True, coauthor_badge="copper"
    )
    # author gets promoted after submission
    paper.human_authors[0].user.badge = "bronze"
    db_session.commit()
    advanced = stage_transition_service.reevaluate_stage1_endorsements(db_session)
    assert paper.id in advanced


def test_self_endorsement_route_still_blocked_for_coauthored_paper(client, db_session):
    # regression guard: the manual /endorse route must still refuse a co-author
    # endorsing their own ai_coauthored paper, independent of the bypass
    paper = make_ai_coauthored_paper(
        db_session, review_stage=1, coauthor_bypass_eligible=False, coauthor_badge="bronze"
    )
    resp = post_as_user(client, paper.human_authors[0].user_id, f"/paper/{paper.id}/endorse")
    assert "cannot endorse" in resp.text.lower() or resp.status_code == 403
