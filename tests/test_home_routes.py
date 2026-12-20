"""Tests for routes/home.py: publication_type-aware queries on /papers-tab.

Covers the Task 9 refactor — /papers-tab gains an optional publication_type
filter driven by the shared _base_query_for_stage/_tab_counts helpers, while
the root "/" route's own rendering is untouched (it always passes no
publication_type, i.e. both categories).
"""
from datetime import datetime, timedelta


def make_published_paper(db_session, **overrides):
    """Build a minimally valid, published Paper row.

    Defaults to status="published", a future stage_entered_at, and sane
    title/abstract. Callers override publication_type/review_stage/etc.
    """
    from models.paper import Paper

    defaults = dict(
        title="A Paper About Something",
        abstract="This paper investigates a research question using a described methodology.",
        status="published",
        stage_entered_at=datetime.utcnow() - timedelta(days=1),
        published_date=datetime.utcnow() - timedelta(days=1),
    )
    defaults.update(overrides)

    paper = Paper(**defaults)
    db_session.add(paper)
    db_session.commit()
    db_session.refresh(paper)
    return paper


def test_papers_tab_filters_by_publication_type(client, db_session):
    gen = make_published_paper(db_session, publication_type="ai_generated", review_stage=1)
    coauth = make_published_paper(db_session, publication_type="ai_coauthored", review_stage=1)
    resp = client.get("/papers-tab?stage=1&publication_type=ai_coauthored")
    assert resp.status_code == 200
    # Anchored on the paper card's href (not a bare str(id)) since small
    # sequential SQLite ids (e.g. "1") collide with unrelated digits
    # elsewhere in the rendered template (SVG viewBox, "v1" version tag).
    assert f'/paper/{coauth.id}"' in resp.text
    assert f'/paper/{gen.id}"' not in resp.text


def test_papers_tab_without_publication_type_returns_both(client, db_session):
    gen = make_published_paper(db_session, publication_type="ai_generated", review_stage=1)
    coauth = make_published_paper(db_session, publication_type="ai_coauthored", review_stage=1)
    resp = client.get("/papers-tab?stage=1")
    assert f'/paper/{gen.id}"' in resp.text
    assert f'/paper/{coauth.id}"' in resp.text


def test_homepage_root_route_still_200s(client, db_session):
    assert client.get("/").status_code == 200
