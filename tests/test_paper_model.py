from models.paper import Paper


def test_can_create_and_query_a_paper(db_session):
    paper = Paper(title="T", abstract="A", submitter_email="a@b.com")
    db_session.add(paper)
    db_session.commit()
    assert db_session.query(Paper).count() == 1
