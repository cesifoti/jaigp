from models.paper import Paper


def test_can_create_and_query_a_paper(db_session):
    paper = Paper(title="T", abstract="A", submitter_email="a@b.com")
    db_session.add(paper)
    db_session.commit()
    assert db_session.query(Paper).count() == 1


def test_paper_defaults_to_ai_generated(db_session):
    paper = Paper(title="T", abstract="A", submitter_email="a@b.com")
    db_session.add(paper)
    db_session.commit()
    db_session.refresh(paper)
    assert paper.publication_type == "ai_generated"
    assert paper.coauthor_responsibility_accepted_at is None
    assert paper.coauthor_bypass_eligible is None
