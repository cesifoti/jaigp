# AI Co-Authored Publication Category Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add "AI Co-Authored" as a second, fully symmetric publication type alongside today's "AI-Generated" papers — its own submission path with a responsibility statement, a screening-gated endorsement bypass for bronze+ co-authors, a visible per-paper revision history, and a restructured homepage with one section per category.

**Architecture:** A new `publication_type` column on `Paper` drives every downstream branch (submission validation, the AI screening outcome handler, the stage-transition service, and the homepage/browse queries). No new tables. The bypass reuses the existing `StageHistory`/governance-rule machinery rather than inventing parallel plumbing. The homepage's existing single "Pipeline" tab browser is split into two instances of the same component, parameterized by `publication_type`.

**Tech Stack:** FastAPI, SQLAlchemy 2.0 (Postgres on dev/prod), Jinja2, HTMX, Tailwind (CDN), pytest/pytest-asyncio (pinned but currently unused — this plan is the first consumer).

**Spec:** `docs/superpowers/specs/2026-12-20-ai-coauthored-category-design.md`

## Global Constraints

- `publication_type` allowed values are exactly `{"ai_generated", "ai_coauthored"}`; default `"ai_generated"`; enforced in application code, not a DB `CHECK` constraint.
- `publication_type` is immutable after submission — no admin-edit path ships in this plan.
- `coauthor_endorsement_bypass_min_badge` governance rule defaults to `"bronze"`.
- New columns are added via `ALTER TABLE ... ADD COLUMN IF NOT EXISTS`, run by hand against both the dev and prod Postgres databases (`SQLAlchemy.create_all()` does not alter existing tables).
- Any new blocking I/O (email sends) must go through `asyncio.to_thread`, matching every existing call site in `routes/submit.py` and `services/screening.py`.
- The daily submission cap (`daily_submission_limit`) is tracked independently per `publication_type`.
- No new color palette, typeface, or layout paradigm — only `primary` (`#2563eb`), `secondary` (`#1e293b`), `accent` (`#10b981`), Inter, and the existing rounded-card/shadow component language from `templates/base.html`.
- Labels are sentence case, never tracked-out ALL CAPS.
- The codebase has zero existing automated tests; this plan's test fixtures (Task 1) are the first ones and must not touch the real dev/prod Postgres database.

## Review Focus

- An `ai_coauthored` paper where no linked human author currently holds a bronze+ badge must still require a real endorsement — the bypass must never fire for an ineligible author line-up, at submission time or later via the reevaluation sweep. (Task 6)
- An `ai_generated` paper's `borderline` screening outcome must keep today's exact behavior (soft-rejection email, paper deleted) — the new `ai_coauthored`-only branch must not change this path's control flow for the existing category. (Task 7)
- A submission with an invalid or missing `publication_type` value, or an `ai_coauthored` submission with the responsibility checkbox unchecked, must be rejected with a 400 before any file is written to disk or any row is committed — not silently defaulted. (Task 4)
- The manual "Endorse" button (`routes/endorsements.py`) must keep blocking a co-author from endorsing their own `ai_coauthored` paper — only the new automatic bypass path may credit that co-author's badge; this plan does not touch `routes/endorsements.py`, so a regression test must prove that guard is still intact. (Task 6)
- A user's daily cap must be computed per `publication_type` — submitting 3 `ai_generated` papers in 24h must not block a 4th submission that is `ai_coauthored`. (Task 4)

---

## File Structure

**Backend:**
- Modify `models/paper.py` — three new `Paper` columns.
- Create `scripts/migrate_ai_coauthored_category.py` — idempotent `ALTER TABLE` migration, run once on dev, once on prod.
- Modify `services/governance.py` — new rule default.
- Modify `scripts/seed_governance.py` — new rule definition (for fresh installs).
- Create `scripts/add_coauthor_bypass_rule.py` — idempotent single-row insert (for the already-seeded dev/prod DBs), mirroring the precedent used for `daily_submission_limit`.
- Modify `services/screening.py` — outcome branching on `publication_type`.
- Modify `services/email.py` — one new notification function.
- Modify `services/stage_transition.py` — bypass method, sweep extension, shared notify helper.
- Modify `routes/submit.py` — form fields, validation, per-type daily cap.
- Modify `routes/home.py` — `publication_type`-aware query helpers threaded through both routes.

**Frontend:**
- Modify `templates/submit.html` — publication-type choice, responsibility statement, checkbox.
- Modify `templates/paper.html` — type badge, revision-history sidebar card.
- Create `templates/components/pipeline_tabs.html` — the tab bar, extracted and parameterized.
- Modify `templates/components/papers_tab_content.html` — parameterized target/pagination.
- Modify `templates/components/paper_card.html` — type badge.
- Modify `templates/home.html` — hero refresh; two per-category sections replacing the single Pipeline section.

**Tests (new):**
- Create `tests/conftest.py`
- Create `tests/test_paper_model.py`
- Create `tests/test_governance_rule.py`
- Create `tests/test_submit_validation.py`
- Create `tests/test_screening_gate.py`
- Create `tests/test_endorsement_bypass.py`
- Create `tests/test_home_routes.py`

---

### Task 1: Test infrastructure

**Files:**
- Create: `tests/conftest.py`
- Create: `tests/test_paper_model.py`

**Interfaces:**
- Produces: a `db_session` pytest fixture (an isolated SQLAlchemy `Session` bound to an in-memory SQLite engine, schema created via `Base.metadata.create_all()`, rolled back/disposed after each test) and a `client` pytest fixture (a FastAPI `TestClient` built from `main.py`'s `app`, with `get_db` overridden via `app.dependency_overrides` to yield from the same `db_session`). Every later task's tests consume these two fixtures by name.

- [ ] **Step 1: Write `tests/conftest.py`**

`db_session` fixture: `create_engine("sqlite:///:memory:")`, import every model module the way `models/database.py`'s `init_db()` does (so all tables register on `Base.metadata`), `Base.metadata.create_all(bind=engine)`, yield a `sessionmaker(bind=engine)()`, close it after the test.

`client` fixture: import `app` from `main`, set `app.dependency_overrides[get_db] = lambda: db_session` (reusing the same session the test uses), yield a `TestClient(app)`, clear the override after.

- [ ] **Step 2: Write the smoke test in `tests/test_paper_model.py`**

```python
def test_can_create_and_query_a_paper(db_session):
    paper = Paper(title="T", abstract="A", submitter_email="a@b.com")
    db_session.add(paper)
    db_session.commit()
    assert db_session.query(Paper).count() == 1
```

- [ ] **Step 3: Run it to verify it passes**

Run: `pytest tests/test_paper_model.py -v`
Expected: PASS. If it fails on a missing-table error, a model module isn't imported in the fixture — add it.

- [ ] **Step 4: Commit**

```bash
git add tests/conftest.py tests/test_paper_model.py
git commit -m "test: add isolated sqlite test fixtures"
```

---

### Task 2: Schema — `publication_type` and related columns

**Files:**
- Modify: `models/paper.py`
- Create: `scripts/migrate_ai_coauthored_category.py`
- Test: `tests/test_paper_model.py`

**Interfaces:**
- Produces: `Paper.publication_type: str` (not null, default `"ai_generated"`), `Paper.coauthor_responsibility_accepted_at: Optional[datetime]`, `Paper.coauthor_bypass_eligible: Optional[bool]`. Every later task reads/writes these three columns by exactly these names.

- [ ] **Step 1: Write the failing test**

```python
def test_paper_defaults_to_ai_generated(db_session):
    paper = Paper(title="T", abstract="A", submitter_email="a@b.com")
    db_session.add(paper)
    db_session.commit()
    db_session.refresh(paper)
    assert paper.publication_type == "ai_generated"
    assert paper.coauthor_responsibility_accepted_at is None
    assert paper.coauthor_bypass_eligible is None
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_paper_model.py::test_paper_defaults_to_ai_generated -v`
Expected: FAIL (`AttributeError: publication_type`)

- [ ] **Step 3: Add the three columns to `models/paper.py`'s `Paper` class**

```python
publication_type = Column(String(30), nullable=False, default="ai_generated", server_default="ai_generated")
coauthor_responsibility_accepted_at = Column(DateTime, nullable=True)
coauthor_bypass_eligible = Column(Boolean, nullable=True)
```
Add `Boolean` to the existing `sqlalchemy` import line. Place them in the "Review pipeline" section, near `review_stage`.

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_paper_model.py -v`
Expected: PASS

- [ ] **Step 5: Write `scripts/migrate_ai_coauthored_category.py`**

Follow the shape of `_migrate_existing_papers()` in `models/database.py`: open a `SessionLocal()`, run (via `db.execute(text(...))`, committing after):
```sql
ALTER TABLE papers ADD COLUMN IF NOT EXISTS publication_type VARCHAR(30) NOT NULL DEFAULT 'ai_generated';
ALTER TABLE papers ADD COLUMN IF NOT EXISTS coauthor_responsibility_accepted_at TIMESTAMP;
ALTER TABLE papers ADD COLUMN IF NOT EXISTS coauthor_bypass_eligible BOOLEAN;
```
Print a confirmation line per statement; this script is run by hand (`python scripts/migrate_ai_coauthored_category.py`) against dev first, then prod — it is not wired into `init_db()`.

- [ ] **Step 6: Run the migration against the dev database and verify**

Run: `cd /var/www/ai_journal_dev && ./venv/bin/python scripts/migrate_ai_coauthored_category.py`
Then: `sudo -u postgres psql jaigp_dev -c "\d papers"` and confirm the three new columns are listed.

- [ ] **Step 7: Commit**

```bash
git add models/paper.py scripts/migrate_ai_coauthored_category.py tests/test_paper_model.py
git commit -m "feat: add publication_type and co-author bypass columns to Paper"
```

---

### Task 3: Governance rule — `coauthor_endorsement_bypass_min_badge`

**Files:**
- Modify: `services/governance.py`
- Modify: `scripts/seed_governance.py`
- Create: `scripts/add_coauthor_bypass_rule.py`
- Test: `tests/test_governance_rule.py`

**Interfaces:**
- Consumes: `models.governance.GovernanceRule` (Task 2 unrelated; this is the existing model — no change to it).
- Produces: `get_rule_value("coauthor_endorsement_bypass_min_badge", db)` returns `"bronze"` whether or not the rule row exists in the DB (fallback via `_DEFAULTS`). Task 6 calls this exact slug.

- [ ] **Step 1: Write the failing test**

```python
def test_coauthor_bypass_badge_default_without_db_row(db_session):
    from services.governance import get_rule_value
    assert get_rule_value("coauthor_endorsement_bypass_min_badge", db_session) == "bronze"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_governance_rule.py -v`
Expected: FAIL (empty string, since the slug isn't in `_DEFAULTS` yet)

- [ ] **Step 3: Add the default to `services/governance.py`'s `_DEFAULTS` dict**

Add `"coauthor_endorsement_bypass_min_badge": "bronze",` alongside the existing `endorser_min_badge_*` entries.

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_governance_rule.py -v`
Expected: PASS

- [ ] **Step 5: Add the rule definition to `scripts/seed_governance.py`'s `RULES` list**

Insert after the `endorsements_required_gold` entry (still inside the `endorsement` section):
```python
{
    "slug": "coauthor_endorsement_bypass_min_badge",
    "section": "endorsement",
    "title": "Co-Author Endorsement Bypass (minimum badge)",
    "description": "Minimum badge a human co-author must hold for an AI Co-Authored paper to skip the endorsement step automatically, once it has cleared the AI screen.",
    "options_json": ["any", "copper", "bronze", "silver", "gold"],
    "default_value": "bronze",
    "is_votable": True,
    "display_order": 5,
},
```

- [ ] **Step 6: Write `scripts/add_coauthor_bypass_rule.py`**

Idempotent single-row insert for the already-seeded dev/prod DBs (mirrors how `daily_submission_limit` was added): open `SessionLocal()`, `if db.query(GovernanceRule).filter(GovernanceRule.slug == "coauthor_endorsement_bypass_min_badge").first(): print("already present"); return`, else construct and add a `GovernanceRule` with the exact fields from Step 5 (`active_value` set equal to `default_value`), commit, call `services.governance.invalidate_cache()`.

- [ ] **Step 7: Run the insert script against dev and verify**

Run: `cd /var/www/ai_journal_dev && ./venv/bin/python scripts/add_coauthor_bypass_rule.py`
Then confirm via `sudo -u postgres psql jaigp_dev -c "SELECT slug, active_value FROM governance_rules WHERE slug = 'coauthor_endorsement_bypass_min_badge';"`

- [ ] **Step 8: Commit**

```bash
git add services/governance.py scripts/seed_governance.py scripts/add_coauthor_bypass_rule.py tests/test_governance_rule.py
git commit -m "feat: add coauthor_endorsement_bypass_min_badge governance rule"
```

---

### Task 4: Submission validation — `publication_type`, responsibility statement, per-type daily cap

**Files:**
- Modify: `routes/submit.py`
- Test: `tests/test_submit_validation.py`

**Interfaces:**
- Consumes: `Paper.publication_type`, `Paper.coauthor_responsibility_accepted_at` (Task 2).
- Produces: `POST /submit` now accepts `publication_type: str = Form("ai_generated")` and `coauthor_responsibility_accepted: bool = Form(False)`. `_submissions_last_24h(user_id, db, publication_type)` gains a required third parameter. Task 5's template must send these two new form fields using these exact names.

- [ ] **Step 1: Write the failing tests**

```python
def test_rejects_invalid_publication_type(client, ...):  # use existing authenticated-session test helper pattern from this task's own fixtures
    resp = post_submit(client, publication_type="not_a_real_type")
    assert resp.status_code == 400

def test_ai_coauthored_requires_responsibility_checkbox(client, ...):
    resp = post_submit(client, publication_type="ai_coauthored", coauthor_responsibility_accepted=False)
    assert resp.status_code == 400
    assert db_session.query(Paper).count() == 0  # nothing committed

def test_ai_coauthored_sets_timestamp_when_accepted(client, db_session, ...):
    resp = post_submit(client, publication_type="ai_coauthored", coauthor_responsibility_accepted=True)
    paper = db_session.query(Paper).order_by(Paper.id.desc()).first()
    assert paper.coauthor_responsibility_accepted_at is not None

def test_ai_generated_never_sets_timestamp(client, db_session, ...):
    resp = post_submit(client, publication_type="ai_generated", coauthor_responsibility_accepted=True)
    paper = db_session.query(Paper).order_by(Paper.id.desc()).first()
    assert paper.coauthor_responsibility_accepted_at is None

def test_daily_cap_is_independent_per_type(client, db_session, ...):
    # seed 3 ai_generated papers for the user in the last 24h directly via db_session,
    # then confirm an ai_coauthored submission still succeeds (not 429)
    ...
```
Write a small local `post_submit(client, **overrides)` helper in the test file that posts `multipart/form-data` to `/submit` with a minimal valid payload (tiny in-memory PDF bytes, one human author, one AI author, one category) and an authenticated session, overriding only the fields each test cares about.

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_submit_validation.py -v`
Expected: FAIL on the new-field tests (422/200 instead of 400, or `TypeError` on the extra `_submissions_last_24h` argument).

- [ ] **Step 3: Implement in `routes/submit.py`**

- Add form parameters to `submit_paper()`: `publication_type: str = Form("ai_generated")`, `coauthor_responsibility_accepted: bool = Form(False)`.
- Right after the existing `paper_details` validation block (categories/AI-author/human-author checks), add:
  ```python
  if publication_type not in ("ai_generated", "ai_coauthored"):
      raise HTTPException(status_code=400, detail="Invalid publication type")
  if publication_type == "ai_coauthored" and not coauthor_responsibility_accepted:
      raise HTTPException(status_code=400, detail="You must accept the co-author responsibility statement to submit an AI Co-Authored paper")
  ```
  (Before any `file_storage.save_pdf`/other I/O, matching the existing validation-before-I/O ordering already in this function.)
- Change `_submissions_last_24h(user_id: int, db: Session)` to `_submissions_last_24h(user_id: int, db: Session, publication_type: str)`, adding `.filter(Paper.publication_type == publication_type)` to its query, and update its one call site to pass `publication_type`.
- In the `Paper(...)` constructor, add `publication_type=publication_type` and `coauthor_responsibility_accepted_at=datetime.utcnow() if publication_type == "ai_coauthored" else None`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_submit_validation.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add routes/submit.py tests/test_submit_validation.py
git commit -m "feat: validate publication_type and co-author responsibility statement on submit"
```

---

### Task 5: Submission form UI — publication-type choice and responsibility statement

**Files:**
- Modify: `templates/submit.html`

**Interfaces:**
- Consumes: `publication_type` / `coauthor_responsibility_accepted` form field names from Task 4 — the inputs this task writes must use exactly those `name` attributes.
- Produces: nothing new consumed by a later task.

- [ ] **Step 1: Add a publication-type radio choice near the top of the form (right after the opening `<form id="submit-form" ...>` at `templates/submit.html:28`)**

Two `<input type="radio" name="publication_type" value="ai_generated" checked>` / `value="ai_coauthored"`, styled as two selectable cards (reuse the existing form-section visual language already in this file — bordered boxes with `border-slate-200`, labels not ALL CAPS), each with one sentence of the explanation copy from the spec's "Intent and why" section.

- [ ] **Step 2: Add the responsibility statement block, shown only when "AI Co-Authored" is selected**

A `<div id="coauthor-responsibility" class="hidden">` containing the statement paragraph (exact wording: draft it now, flag it in the commit message as "draft copy — needs Cesar's review before ships to prod") and a required checkbox `<input type="checkbox" name="coauthor_responsibility_accepted" required>`. Toggle `.hidden` with a small inline `<script>` listening for `change` on the two radio inputs — when `ai_coauthored` is selected, remove `.hidden` and set the checkbox `required`; when `ai_generated` is selected, add `.hidden` and remove `required` (so the browser never blocks submission on a hidden required field).

- [ ] **Step 3: Manually verify in a browser**

Run the dev server, open `/submit`, toggle between the two radio options, confirm the statement block appears/disappears and the checkbox is required only when visible, then submit one real `ai_coauthored` paper end-to-end on dev and confirm it lands with `coauthor_responsibility_accepted_at` set (query dev DB directly).

- [ ] **Step 4: Commit**

```bash
git add templates/submit.html
git commit -m "feat: add publication type choice and responsibility statement to submit form"
```

---

### Task 6: Endorsement bypass — `advance_to_endorsed_via_coauthorship` and the reevaluation sweep

**Files:**
- Modify: `services/stage_transition.py`
- Test: `tests/test_endorsement_bypass.py`

**Interfaces:**
- Consumes: `Paper.publication_type`, `Paper.coauthor_bypass_eligible` (Task 2); `get_rule_value`, `badges_at_or_above` (existing, `services/governance.py`); `coauthor_endorsement_bypass_min_badge` rule (Task 3).
- Produces: `StageTransitionService.advance_to_endorsed_via_coauthorship(paper_id: int, db: Session) -> bool`; `StageTransitionService._qualifying_coauthor_id(paper_id: int, db: Session) -> Optional[int]`; a private `_notify_unreachable_authors(paper_id: int, db: Session) -> None` shared by `advance_to_endorsed` and the new method. Task 7's screening code calls `advance_to_endorsed_via_coauthorship` by this exact name — this task must land first since it's the dependency.

- [ ] **Step 1: Write the failing tests**

```python
def test_bypass_advances_eligible_paper_with_bronze_coauthor(db_session):
    paper = make_ai_coauthored_paper(db_session, review_stage=1, coauthor_bypass_eligible=True, coauthor_badge="bronze")
    assert stage_transition_service.advance_to_endorsed_via_coauthorship(paper.id, db_session) is True
    db_session.refresh(paper)
    assert paper.review_stage == 2
    history = db_session.query(StageHistory).filter(StageHistory.paper_id == paper.id).order_by(StageHistory.id.desc()).first()
    assert history.trigger_type == "coauthor_endorsement"

def test_bypass_blocked_when_not_eligible(db_session):
    paper = make_ai_coauthored_paper(db_session, review_stage=1, coauthor_bypass_eligible=False, coauthor_badge="bronze")
    assert stage_transition_service.advance_to_endorsed_via_coauthorship(paper.id, db_session) is False
    db_session.refresh(paper)
    assert paper.review_stage == 1

def test_bypass_blocked_when_no_qualifying_badge(db_session):
    paper = make_ai_coauthored_paper(db_session, review_stage=1, coauthor_bypass_eligible=True, coauthor_badge="copper")
    assert stage_transition_service.advance_to_endorsed_via_coauthorship(paper.id, db_session) is False

def test_reevaluate_sweep_catches_late_badge_upgrade(db_session):
    paper = make_ai_coauthored_paper(db_session, review_stage=1, coauthor_bypass_eligible=True, coauthor_badge="copper")
    # author gets promoted after submission
    paper.human_authors[0].user.badge = "bronze"
    db_session.commit()
    advanced = stage_transition_service.reevaluate_stage1_endorsements(db_session)
    assert paper.id in advanced

def test_self_endorsement_route_still_blocked_for_coauthored_paper(client, db_session):
    # regression guard: the manual /endorse route must still refuse a co-author
    # endorsing their own ai_coauthored paper, independent of the bypass
    paper = make_ai_coauthored_paper(db_session, review_stage=1, coauthor_bypass_eligible=False, coauthor_badge="bronze")
    resp = post_as_user(client, paper.human_authors[0].user_id, f"/endorsements/{paper.id}/endorse")
    assert "cannot endorse" in resp.text.lower() or resp.status_code == 403
```
Write a `make_ai_coauthored_paper(db_session, review_stage, coauthor_bypass_eligible, coauthor_badge)` helper that creates a `User` with the given badge, a `Paper` with `publication_type="ai_coauthored"`, the given `review_stage`/`coauthor_bypass_eligible`, and a `PaperHumanAuthor` linking them. Reuse (or add a thin wrapper around) the authenticated-`TestClient`-POST helper already written for Task 4/5's tests for `post_as_user`.

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_endorsement_bypass.py -v`
Expected: FAIL (`AttributeError: advance_to_endorsed_via_coauthorship`)

- [ ] **Step 3: Factor `_notify_unreachable_authors` out of `advance_to_endorsed`**

Move the existing `try: from services.notification import notify_unreachable_authors_ready ... except Exception as e: print(...)` block (currently inline at the end of `advance_to_endorsed`) into a new private method `_notify_unreachable_authors(self, paper_id: int, db: Session) -> None` with the same body, and call it from `advance_to_endorsed` in place of the inline block.

- [ ] **Step 4: Add `_qualifying_coauthor_id`**

```python
def _qualifying_coauthor_id(self, paper_id: int, db: Session):
    """Return a user_id of a human co-author who currently meets the
    governed bypass badge threshold, else None."""
```
Mirror `_qualifying_endorser_id`'s shape: join `PaperHumanAuthor` to `User` on `paper_id`, filter `User.badge.in_(badges_at_or_above(get_rule_value("coauthor_endorsement_bypass_min_badge", db)))`, return the first match's `user_id` or `None`.

- [ ] **Step 5: Add `advance_to_endorsed_via_coauthorship`**

```python
def advance_to_endorsed_via_coauthorship(self, paper_id: int, db: Session) -> bool:
```
Load the paper; return `False` if missing, `paper.review_stage != 1`, `paper.publication_type != "ai_coauthored"`, or `paper.coauthor_bypass_eligible is not True`. Otherwise call `_qualifying_coauthor_id`; if `None`, return `False`. Else call `self._record_transition(paper=paper, from_stage=1, to_stage=2, triggered_by_user_id=qualifying_id, trigger_type="coauthor_endorsement", db=db)`, then `self._notify_unreachable_authors(paper_id, db)`, return `True`.

- [ ] **Step 6: Extend `reevaluate_stage1_endorsements` to also try the bypass path**

Inside its per-paper loop, after the existing `endorser_id = self._qualifying_endorser_id(...)` attempt fails to advance (or has nothing to try), add: if `paper.publication_type == "ai_coauthored"` and not yet advanced, call `self.advance_to_endorsed_via_coauthorship(paper.id, db)` and append to `advanced` if it returns `True`. Do not call it for papers already advanced by the endorsement path in the same pass.

- [ ] **Step 7: Run tests to verify they pass**

Run: `pytest tests/test_endorsement_bypass.py -v`
Expected: PASS

- [ ] **Step 8: Commit**

```bash
git add services/stage_transition.py tests/test_endorsement_bypass.py
git commit -m "feat: add screening-gated endorsement bypass for AI Co-Authored papers"
```

---

### Task 7: Screening gate — outcome branching on `publication_type`

**Files:**
- Modify: `services/screening.py`
- Modify: `services/email.py`
- Test: `tests/test_screening_gate.py`

**Interfaces:**
- Consumes: `Paper.publication_type`, `Paper.coauthor_bypass_eligible` (Task 2); `stage_transition_service.advance_to_screened` (existing, unchanged signature); `stage_transition_service.advance_to_endorsed_via_coauthorship` (Task 6 — must exist before this task starts).
- Produces: `email_service.send_coauthor_needs_endorsement(to_email: str, paper_title: str, paper_url: str) -> bool`. `_screen_paper` now sets `Paper.coauthor_bypass_eligible` for `ai_coauthored` papers and, on `pass`, calls `stage_transition_service.advance_to_endorsed_via_coauthorship` immediately after `advance_to_screened`.

- [ ] **Step 1: Write the failing tests**

```python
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
```
Write a `make_paper(db_session, **overrides)` helper at the top of the test file that builds a minimally valid `Paper` + one `PaperHumanAuthor` row (needed by `_screen_paper`'s author lookup), with sane defaults the four tests above only override `publication_type` and `status` on. Patch `services.email.email_service`'s send methods to no-ops via `monkeypatch` so no real email code runs.

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_screening_gate.py -v`
Expected: FAIL on the three `ai_coauthored` tests (today's code always deletes on borderline/reject regardless of type).

- [ ] **Step 3: Add `send_coauthor_needs_endorsement` to `services/email.py`**

Signature: `def send_coauthor_needs_endorsement(self, to_email: str, paper_title: str, paper_url: str) -> bool`. Follow the exact structure of `send_screening_pass` (same class, same subject/body-building pattern) immediately below it. Body copy: tell the author their submission needs one community endorsement to move forward — do not use the words "screen," "filter," or "quack" anywhere in the copy (per spec).

- [ ] **Step 4: Rewrite the outcome handling in `services/screening.py`'s `_screen_paper`**

After computing `outcome`/`confidence`/`concern` (unchanged) and before building the `SubmissionScreening` record, branch:

```python
is_coauthored_borderline_kept = (
    paper.publication_type == "ai_coauthored" and outcome == "borderline"
)
```

- When `outcome == "pass"`: unchanged, except immediately after `stage_transition_service.advance_to_screened(...)`, if `paper.publication_type == "ai_coauthored"`: set `paper_obj = db.query(Paper).filter(Paper.id == paper_id).first(); paper_obj.coauthor_bypass_eligible = True; db.commit()`, then call `stage_transition_service.advance_to_endorsed_via_coauthorship(paper_id, db)` (Task 6's method — already exists at this point).
- When `is_coauthored_borderline_kept`: do **not** delete the paper. Set `paper.coauthor_bypass_eligible = False`. Build the `SubmissionScreening` record with `paper_id=paper_id` (not `None`, unlike today's "borderline/reject → None" rule). Call `stage_transition_service.advance_to_screened(paper_id, user_id or 0, db)`. Send `send_coauthor_needs_endorsement` (via `asyncio.to_thread`, same pattern as the other sends in this function) instead of `send_borderline_rejection`/`send_borderline_strike`. Skip the existing "delete paper" try/except entirely for this branch.
- All other cases (`ai_generated` + borderline, either type + reject, `ai_generated` low-confidence-reject-as-borderline) keep today's code path unchanged — this means the existing `if outcome == "pass": ... else: ...` structure becomes `if outcome == "pass": ... elif is_coauthored_borderline_kept: ... else: ...` (today's `else` block, untouched).

- [ ] **Step 5: Run tests to verify they pass**

Run: `pytest tests/test_screening_gate.py -v`
Expected: PASS

- [ ] **Step 6: As a small, explicitly-scoped addition, fix `_SCREENING_PROMPT`'s self-description in `services/screening.py` so it isn't misleading for the new category**

The prompt currently opens "You are a quality-control screener for JAIGP (Journal for AI Generated Papers)" and says not to reject "The paper being AI-generated (this is expected and desired)." Both statements already describe a content-quality screen that doesn't care about authorship split, so the minimal fix is wording only: broaden the opening line to describe JAIGP as publishing both AI-generated and AI co-authored work, and reword the "do not reject" bullet to "The paper's AI involvement, whichever form it takes (fully AI-generated or AI co-authored)." Do not change REJECT/BORDERLINE/PASS criteria. Flag this wording in the commit message as draft copy for Cesar's review.

- [ ] **Step 7: Commit**

```bash
git add services/screening.py services/email.py tests/test_screening_gate.py
git commit -m "feat: gate co-author endorsement bypass eligibility on the AI screening outcome"
```

---

### Task 8: Paper detail page — type badge and revision-history timeline

**Files:**
- Modify: `templates/paper.html`

**Interfaces:**
- Consumes: `paper.publication_type` (Task 2), `paper.stage_history` (existing relationship, `models/paper.py:76`), `paper.review_cycle` (existing column).

- [ ] **Step 1: Add a type badge next to the title**

In the header block (`templates/paper.html`, right after the author byline `</div>` at line 35, before the status-badge `{% if %}` at line 38), add a small pill: `{% if paper.publication_type == "ai_coauthored" %}` → `bg-accent/10 text-accent` pill reading "AI Co-Authored"; `{% else %}` → `bg-primary/10 text-primary` pill reading "AI-Generated". Sentence case, matching the existing pipeline-progress pill styling (`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium`) already used a few lines below at line 108.

- [ ] **Step 2: Add a "Paper History" sidebar card**

Immediately after the "Version History" card's closing `{% endif %}` (`templates/paper.html:615`), before the "Paper Stats" card, add a new card using the same shell as its neighbors (`bg-white rounded-lg shadow-sm border border-slate-200 p-6`), titled "Paper History". Inside:
- One line: `Submitted {{ paper.submission_date|format_date("%b %d, %Y") }}`.
- If `paper.review_cycle > 1`: a line `Revised {{ paper.review_cycle - 1 }} time{{ 's' if paper.review_cycle - 1 != 1 else '' }}`.
- A chronological list from `paper.stage_history|sort(attribute='created_at')`, each row showing `{{ event.created_at|format_date("%b %d, %Y") }}` and a plain-language label for `event.trigger_type`, via a `{% set %}` dict defined once at the top of this block:
  ```jinja
  {% set event_labels = {
      "submission": "Submitted",
      "ai_screening_pass": "Passed AI screening",
      "endorsement": "Endorsed",
      "coauthor_endorsement": "Endorsed by a co-author's badge",
      "ai_review_submitted": "Sent to AI review",
      "ai_review_complete": "Completed AI review",
      "human_review_complete": "Completed human peer review",
      "editorial_accept": "Accepted",
      "desk_rejection": "Returned for revision",
      "admin_override": "Advanced by an editor",
      "admin_rewind": "Returned by an editor",
  } %}
  ```
  Fall back to the raw `event.trigger_type` (never shown to mean anything secret) if a key is missing.

- [ ] **Step 3: Manually verify in a browser**

On dev, open a paper with at least one desk-rejection in its history (or create one via the admin force-advance/rewind tools) and confirm the type badge and the full chronological history render correctly, including the "Revised N times" line.

- [ ] **Step 4: Commit**

```bash
git add templates/paper.html
git commit -m "feat: show publication type and revision history on the paper detail page"
```

---

### Task 9: Homepage backend — `publication_type`-aware tab counts and queries

**Files:**
- Modify: `routes/home.py`
- Test: `tests/test_home_routes.py`

**Interfaces:**
- Consumes: `Paper.publication_type` (Task 2).
- Produces: `_tab_counts(db: Session, publication_type: str = None) -> dict[int, int]`; `_base_query_for_stage(db: Session, stage: int, publication_type: str = None) -> Query`; `_order_cols_for_stage(stage: int) -> tuple`. `GET /papers-tab` gains an optional `publication_type: str = Query(None)` parameter (`homepage()` does not — see Step 5's note; the root `/` route always renders both categories, so it has no use for a single `publication_type` filter). Task 10's templates call `/papers-tab` with `&publication_type=...` using this exact param name.

- [ ] **Step 1: Write the failing tests**

```python
def test_papers_tab_filters_by_publication_type(client, db_session):
    gen = make_published_paper(db_session, publication_type="ai_generated", review_stage=1)
    coauth = make_published_paper(db_session, publication_type="ai_coauthored", review_stage=1)
    resp = client.get("/papers-tab?stage=1&publication_type=ai_coauthored")
    assert resp.status_code == 200
    assert str(coauth.id) in resp.text
    assert str(gen.id) not in resp.text

def test_papers_tab_without_publication_type_returns_both(client, db_session):
    gen = make_published_paper(db_session, publication_type="ai_generated", review_stage=1)
    coauth = make_published_paper(db_session, publication_type="ai_coauthored", review_stage=1)
    resp = client.get("/papers-tab?stage=1")
    assert str(gen.id) in resp.text and str(coauth.id) in resp.text

def test_homepage_root_route_still_200s(client, db_session):
    assert client.get("/").status_code == 200
```
Write `make_published_paper(db_session, **overrides)` as a small helper (status="published", a future stage_entered_at, sane title/abstract).

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_home_routes.py -v`
Expected: FAIL on the filter test (`publication_type` param doesn't exist yet, or is silently ignored).

- [ ] **Step 3: Extract `_tab_counts` and the stage→query/order-cols helpers in `routes/home.py`**

```python
def _order_cols_for_stage(stage: int) -> tuple:
```
Pure function: returns the exact `order_cols` tuples already written inline for `stage == -3`, `stage in (-2, 0)` / default, matching today's behavior per stage (no behavior change, just extraction).

```python
def _base_query_for_stage(db: Session, stage: int, publication_type: str = None) -> "Query":
```
Reproduces today's per-stage `db.query(Paper).filter(...)` branches (the `stage == -3`, `stage in (-2,)`, `stage == 0`, `elif review_stages`, `else` empty-tab cases, each exactly as they exist today in `homepage()`/`papers_tab()`), additionally chaining `.filter(Paper.publication_type == publication_type)` whenever `publication_type` is not `None`.

```python
def _tab_counts(db: Session, publication_type: str = None) -> dict:
```
Reproduces today's inline tab-counts block (the `tab_counts[0] = ...` plus the `for tab in range(1, 6)` loop, currently pasted three times across `homepage()`/`papers_tab()`), adding the same conditional `publication_type` filter to each sub-query.

- [ ] **Step 4: Replace every inline duplicate with calls to the three helpers**

In `homepage()` and `papers_tab()`, replace each of the three copy-pasted tab-counts blocks with `_tab_counts(db)` (no behavior change — `publication_type` stays `None` at every existing call site in this step). Replace the per-stage base-query construction with `_base_query_for_stage(db, stage)` + `_order_cols_for_stage(stage)` wherever it's safe to do so without changing today's pagination/`-1`"Recent Movements" special-case logic (leave `stage == -1` as-is; it has no `publication_type`-filterable equivalent needed by this plan since the homepage's per-category sections don't include a "Recent" tab — see Task 10).

- [ ] **Step 5: Add the `publication_type` query parameter to `papers_tab()` only**

Add `publication_type: str = Query(None)` to `papers_tab()`'s signature only (`papers_tab_recent` keeps its current signature — Task 10 does not add a per-category "Recent" tab). Thread it into every call to the three helpers from Step 3 inside `papers_tab()`. Pass `publication_type` into its template context so Task 10's `papers_tab_content.html` can echo it back into pagination links. Do **not** add a `publication_type` parameter to `homepage()` — Task 10 replaces its single-pipeline rendering with two always-both-categories sections (see Task 10 Step 5), so the root route never needs to filter by a single type; `_tab_counts`/`_base_query_for_stage` are called twice from `homepage()` instead (once per category, each with its own hardcoded `publication_type` argument), not driven by a query parameter.

- [ ] **Step 6: Run tests to verify they pass**

Run: `pytest tests/test_home_routes.py -v`
Expected: PASS

- [ ] **Step 7: Commit**

```bash
git add routes/home.py tests/test_home_routes.py
git commit -m "feat: add publication_type filtering to homepage pipeline queries"
```

---

### Task 10: Homepage frontend — two per-category pipeline sections

**Files:**
- Create: `templates/components/pipeline_tabs.html`
- Modify: `templates/components/papers_tab_content.html`
- Modify: `templates/components/paper_card.html`
- Modify: `templates/home.html`
- Modify: `routes/home.py`

**Interfaces:**
- Consumes: `publication_type` query param and template context (Task 9); `/papers-tab` route (Task 9).

This task does not touch `routes/issues.py` or its templates. That router is a year/month archive browser, unrelated to the stage-tab "Pipeline" component this task is splitting — the spec's mention of `/issues` for "View all" was written before confirming this; "View all" instead links to `/?publication_type=...`, which gets the full interactive version of the same per-category tab browser already on the homepage (Task 10 Step 6), matching the spec's actual intent (seeing a category's full stage breakdown) more directly than the date-archive page would.

- [ ] **Step 1: Extract `templates/components/pipeline_tabs.html` from `templates/home.html`'s current tabs block (lines 149-209)**

Parameterize on the context variables already in scope wherever it's included: `stage`, `stage_counts`, and two new ones the caller must set before including it — `tabs_group_id` (e.g. `"pipeline-tabs-ai_generated"`) and `publication_type` (`"ai_generated"`, `"ai_coauthored"`, or unset for an unscoped instance). Every `hx-get="/papers-tab?stage=..."` URL in this file appends `&publication_type={{ publication_type }}` only `{% if publication_type %}`. Every `id="pipeline-tabs"` becomes `id="{{ tabs_group_id }}"`. Every `hx-target="#papers-content"` becomes `hx-target="#{{ content_target_id }}"` (new required variable). Drop the "Recent Movements" and "Most Viewed" meta-tabs and the separator between them and the stage tabs from this extracted version when `publication_type` is set — a per-category section keeps the `All` tab plus stages 0-5 (mirroring the mockup iterated with Cesar: a 7-button row, not today's 9).

- [ ] **Step 2: Parameterize the JS `setActiveTab` function (in `templates/home.html`, where it's currently defined)**

Change its signature to `setActiveTab(clicked, stageNum, groupId)`. Replace the hardcoded `document.querySelectorAll('#pipeline-tabs button')` with `document.querySelectorAll('#' + groupId + ' button')`. Update every `onclick="setActiveTab(this, N)"` call site (now inside `pipeline_tabs.html`) to `onclick="setActiveTab(this, N, '{{ tabs_group_id }}')"`.

- [ ] **Step 3: Parameterize `templates/components/papers_tab_content.html`**

Add two variables read at the top with defaults: `{% set content_target_id = content_target_id | default('papers-content') %}` and `{% set publication_type = publication_type | default(None) %}`. Every pagination button's `hx-get="/papers-tab?stage={{ stage }}&page=..."` gains `{% if publication_type %}&publication_type={{ publication_type }}{% endif %}`, and every `hx-target="#papers-content"` in this file becomes `hx-target="#{{ content_target_id }}"`.

- [ ] **Step 4: Add a type badge to `templates/components/paper_card.html`**

Next to the existing stage-indicator overlay (the `<div class="absolute top-2 right-2">` block at line 29), add a second small overlay at `top-2 left-2` reading "AI-Generated" (`bg-primary/90 text-white`) or "AI Co-Authored" (`bg-accent/90 text-white`) based on `paper.publication_type`, matching the sizing/shape of the existing stage badge (`text-[10px] font-semibold ... rounded ... shadow-sm`).

- [ ] **Step 5: Update `routes/home.py`'s `homepage()` to supply a `sections` list**

For the root `/` route only (not `/papers-tab`), compute both categories' data using Task 9's helpers: read `ai_generated_stage`/`ai_coauthored_stage` query params (`Query(-2)` each, independent of each other), and for each category call `_base_query_for_stage`/`_order_cols_for_stage`/`_tab_counts` to build one dict:
```python
{"type": "ai_generated", "title": "AI-Generated Papers", "papers": [...], "tab_counts": {...},
 "stage": ..., "stage_name": ..., "page": 1, "total_pages": ..., "total_papers": ...}
```
and the `ai_coauthored` equivalent (`title`: `"AI Co-Authored Papers"`). Pass `"sections": [ai_generated_dict, ai_coauthored_dict]` in the template context, in that order.

- [ ] **Step 6: Replace `templates/home.html`'s single "Papers Section with Pipeline Tabs" block with a loop over `sections`**

Remove the block at lines 138-215 (the `<h2>Pipeline</h2>` section through the closing `</div>` of `#papers-content`) and the now-superseded inline tabs markup (now living in `pipeline_tabs.html`). In its place:
```jinja
{% for section in sections %}
  {% set type = section.type %}
  {% set stage = section.stage %}
  {% set stage_counts = section.tab_counts %}
  {% set papers = section.papers %}
  {% set stage_name = section.stage_name %}
  {% set page = section.page %}
  {% set total_pages = section.total_pages %}
  {% set total_papers = section.total_papers %}
  {% set tabs_group_id = 'pipeline-tabs-' + type %}
  {% set content_target_id = 'papers-content-' + type %}
  {% set publication_type = type %}
  <div id="{{ type }}" class="scroll-mt-20">
    <!-- heading: section.title, "New" badge when type == 'ai_coauthored', one explanation
         paragraph (copy from the spec's per-category descriptions already drafted in the
         mockup iterations), a "Submit a ... Paper" button, and a "View all →" link to
         /?{{ type }}_stage=-2#{{ type }} (sets this section's own stage filter to "All"
         and scrolls to it — there is no cross-category filtered view; each section already
         shows its own full stage breakdown via its own tab bar, so "View all" never needs
         to leave the homepage) -->
    {% include 'components/pipeline_tabs.html' %}
    <div id="{{ content_target_id }}">
      {% include 'components/papers_tab_content.html' %}
    </div>
  </div>
{% endfor %}
```
`papers_tab_content.html` (Step 3) already reads `stage`/`stage_counts`/`papers`/`page`/`total_pages`/`total_papers`/`publication_type`/`content_target_id` from context, which the `{% set %}` lines above populate per iteration. The `id="{{ type }}"` wrapper (i.e. `id="ai_generated"` / `id="ai_coauthored"`) is also what Task 11's hero anchor pills (`href="#ai_generated"` / `href="#ai_coauthored"`) and the "View all" links above jump to; `scroll-mt-20` keeps the sticky nav from covering the heading when the browser jumps there.

- [ ] **Step 7: Manually verify in a browser**

On dev: load `/`, confirm two independent sections render with correct per-category counts, click a stage tab in one section and confirm only that section's content swaps (the other section's tabs/content must not reset), resize to mobile width and confirm the tab row still scrolls horizontally without breaking layout, and confirm `View all →` scrolls to its own section with that section's stage filter reset to "All".

- [ ] **Step 8: Commit**

```bash
git add templates/components/pipeline_tabs.html templates/components/papers_tab_content.html templates/components/paper_card.html templates/home.html routes/home.py
git commit -m "feat: split the homepage pipeline browser into two per-category sections"
```

---

### Task 11: Hero visual refresh

**Files:**
- Modify: `templates/home.html`

**Interfaces:**
- None — purely visual, no new variables consumed or produced.

- [ ] **Step 1: Replace the hero card's background and border**

Change `templates/home.html`'s hero `<div class="bg-white rounded-lg shadow-sm border border-slate-200 p-8 md:p-12 mb-8">` (line 7) to `<div class="bg-primary/5 rounded-2xl shadow-lg border border-primary/10 p-8 md:p-14 mb-8">`.

- [ ] **Step 2: Enlarge and tighten the headline**

Change the `<h1>` classes from `text-3xl md:text-4xl font-bold` to `text-4xl md:text-5xl font-extrabold tracking-tight`.

- [ ] **Step 3: Replace the three-button CTA row with the two category-submit buttons**

Replace the `Submit`/`Browse`/`Prompt` row (lines 20-30) with exactly two buttons: "Submit an AI-Generated Paper" linking to `/submit?type=ai_generated` (or plain `/submit` — the submit form's own radio default is `ai_generated`, so a query param is optional polish, not required) styled `bg-primary`, and "Submit an AI Co-Authored Paper" linking similarly with `ai_coauthored`, styled `bg-accent`. Each gets a small neutral document/upload SVG icon (not an "AI sparkle" glyph) and `hover:-translate-y-0.5 hover:shadow-lg transition-all duration-200`.

- [ ] **Step 4: Add the category-anchor divider below the CTAs**

Below the two buttons, add a thin `<div style="background:linear-gradient(90deg,#2563eb,#10b981)" class="h-px w-40 mx-auto my-4"></div>` followed by two small pill links to `#ai_generated`/`#ai_coauthored` (the two section ids from Task 10 Step 6 — note the underscore, matching `publication_type`'s own values, not a hyphen), matching the mockup iterated with Cesar this session.

- [ ] **Step 5: Add the one-time fade-up entrance**

Add a `.hero-in` class to the hero card and a small `<style>` block (or an existing `<style>` block in `base.html`'s `extra_head`, builder's choice of location) defining `@keyframes heroIn { from { opacity: 0; transform: translateY(8px); } to { opacity: 1; transform: translateY(0); } } .hero-in { animation: heroIn 0.5s ease-out; } @media (prefers-reduced-motion: reduce) { .hero-in { animation: none; } }`.

- [ ] **Step 6: Manually verify in a browser**

On dev, load `/`, confirm the hero reads as a light blue-tinted card (not white, not dark, not saturated), confirm the two buttons go to `/submit` with the right type pre-selectable, confirm the fade-in plays once on load and is absent when the OS "reduce motion" setting is on (toggle it in browser devtools' rendering panel), and take a screenshot to compare against the approved mockup state from this session's design conversation.

- [ ] **Step 7: Commit**

```bash
git add templates/home.html
git commit -m "feat: refresh homepage hero visual treatment"
```

---

## Deployment (after all tasks pass review)

1. Run `scripts/migrate_ai_coauthored_category.py` and `scripts/add_coauthor_bypass_rule.py` against dev (already done in Tasks 2-3) — confirm `jaip-dev.service` restarts cleanly and `/`, `/submit`, and an existing paper's detail page all load without error.
2. Submit one real `ai_coauthored` paper end-to-end on dev: verify screening, the bypass firing for a bronze+ co-author, and the homepage/paper-page rendering, matching the Review Focus checks above.
3. Run both migration scripts against prod, restart `jaip@800{2,3,4}.service`, spot-check the same pages on prod.
4. Commit and `git push origin main` (per this project's standing practice — the repo is public).
