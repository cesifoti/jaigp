def test_coauthor_bypass_badge_default_without_db_row(db_session, monkeypatch):
    # Disable the Redis cache for this test: the shared Redis may hold a stale
    # "gov:" entry for this slug, and the test must exercise the DB/_DEFAULTS path.
    monkeypatch.setattr("services.cache.check_redis_connection", lambda: False)
    from services.governance import get_rule_value
    assert get_rule_value("coauthor_endorsement_bypass_min_badge", db_session) == "bronze"
