# AI Co-Authored publication category — design

## Intent and why

JAIGP today only supports one publication type: papers where the AI does the
core intellectual work (framing the question, running the analysis, drafting
the text) under a human prompter's supervision — "AI-Generated." Every paper
requires ≥1 named human author and ≥1 named AI author
(`PaperHumanAuthor`/`PaperAIAuthor`), and nothing in the schema distinguishes
"AI did the core work" from "a human did the core work and AI merely assisted."

This feature adds a second, equally first-class publication type —
**AI Co-Authored** — for papers a human scholar leads and takes full
responsibility for, where AI is a working collaborator (writing partner,
analyst, research aide) rather than the primary author. The analogy is a
journal accepting multiple manuscript types (articles, research reports,
perspectives): both types live inside the single JAIGP brand, with full,
symmetric community rights, not a second sub-brand or sibling journal.

## Goals

- Add `publication_type` as a first-class, extensible dimension on `Paper`,
  distinguishing `ai_generated` (existing behavior) from `ai_coauthored` (new).
- Give AI Co-Authored papers one earned shortcut: a bronze-or-higher human
  co-author's own participation can fully substitute for the external
  endorsement requirement, since that author's own involvement in writing the
  paper is itself a form of vetting.
- Require every AI Co-Authored submission to explicitly accept a
  responsibility statement ("the human authors take full responsibility for
  the contents of the paper") before the form can be submitted.
- Restructure the homepage: refresh the hero (visual polish only, same brand),
  and add two scrollable sections — "AI-Generated Papers" and "AI Co-Authored
  Papers" — each with its own explanation, its own stage-tab browsing (with
  counts, matching today's pipeline-tab component), and its own submit CTA.
  Deeper per-type browsing ("View all") lives on a dedicated page.
- Preserve every existing community right identically across both categories
  (voting on governance rules, badge-based eligibility, etc.) except where
  this document explicitly calls out a difference.
- Make each paper's full stage/revision history visible on its own page —
  when it was submitted, how many times it's been revised, and what happened
  at each step. Applies to every paper, not just AI Co-Authored ones (see
  "Paper history & revision timeline" below).
- Keep the existing visual identity (Inter font; primary/secondary/accent
  Tailwind colors; rounded white cards; the real JAIGP and Reviewer3 logos)
  — this is a light visual refresh of the touchpoints this feature creates,
  not a sitewide redesign.

## Non-goals (explicitly out of scope for this round)

- A full sitewide visual redesign. Templates this feature doesn't touch keep
  their current look.
- Differentiated AI-review criteria or Reviewer3 `review_mode` per category.
  `services/reviewer3.py`'s `submit_paper()` already accepts a `review_mode`
  parameter, so this is a cheap follow-on if wanted later — not part of this
  change.
- Any change to the screening *logic* beyond correcting self-description text
  that would otherwise be misleading once a second category exists (see "Left
  to the builder").
- A third publication type (e.g. "Perspectives"). The schema is deliberately
  designed so adding one later is a new allowed value, not a migration — but
  none ships now.
- Fixing broader pre-existing audit findings not required by this feature
  (CSRF tokens, CSP `unsafe-inline`, image decompression-bomb guard, the
  codebase's sitewide lack of test coverage). Tracked separately in project
  memory; not a blocker for this feature.

## Anti-goals (would make this a failure even if "it works")

- Either category feeling like a second-class citizen of the other — data
  model, endorsement path, and voting rights must be genuinely symmetric
  except where this document explicitly says otherwise.
- A homepage that gets heavier or more cluttered. The per-type stage-tab
  browsers are additive, but "How it works," the governance CTA, and the
  closing statement stay singular — shared by both categories, not duplicated.
- Inferring `publication_type` from unstructured text (e.g. parsing the
  free-text `ai_role` field). It must be an explicit, auditable choice the
  submitter makes at submission time.
- A visual refresh that reads as a generic, templated redesign disconnected
  from JAIGP's actual brand. (An editorial serif/hairline-rule direction was
  tried and explicitly rejected mid-design this session as "looks like a
  generic Claude site" — the direction below is what was approved instead.)

## Constraints

- The codebase has **zero automated test coverage** today (confirmed by a
  full-codebase audit, Dec 2026) — `pytest`/`pytest-asyncio` are pinned in
  `requirements.txt` but unused. This feature's new logic (the endorsement
  bypass, category validation) should ship with at least basic tests, since
  there is no regression net to catch mistakes any other way.
- SQLAlchemy's `create_all()` does not alter existing tables — new columns
  need an explicit `ALTER TABLE ... ADD COLUMN IF NOT EXISTS` migration run by
  hand against both the dev and prod Postgres databases (a known, previously
  documented project gotcha).
- Dev (`/var/www/ai_journal_dev`, port 8005, `jaip-dev.service`) and prod
  (`/var/www/ai_journal`, ports 8002-8004, `jaip@800{2,3,4}.service`) must be
  kept in sync; build and fully verify on dev first, per established project
  workflow.
- Governance rules are read at runtime via `services/governance.py`'s
  `get_rule_value`/`get_rule_value_int`, keyed by strings like
  `{rule}_{badge}`. Any new votable threshold follows this exact pattern.
  Seeding only runs on empty tables, so a new rule needs a manual, idempotent
  insert into both DBs (the established precedent is the `daily_submission_limit`
  rule added in commit `1f09b3d`).
- Any new code that calls out to email or another blocking I/O path must use
  `asyncio.to_thread` (or native async), per the event-loop-blocking bug fixed
  earlier this session — not a new instance of that same mistake.

## Approaches considered

Most forks here were already resolved through live discussion; this section
records what was considered, for the builder's context.

1. **Schema shape**: a boolean `is_ai_generated` flag vs. an open, extensible
   `publication_type` string. Picked the extensible string — the brand
   intentionally analogizes to a journal with *multiple* manuscript types
   over time, not just these two.
2. **Endorsement-bypass strength**: partial credit (the co-author counts as
   one of N required endorsements) vs. a full bypass (their participation
   alone is sufficient). Picked full bypass, per explicit instruction.
3. **Bypass eligibility**: require every named human co-author to meet the
   badge bar vs. any single qualifying co-author being enough. Picked "any
   one is enough," confirmed explicitly.
4. **Homepage structure**: a tab switcher between categories vs. two
   always-visible scrollable sections vs. two fully separate landing pages
   under their own URLs. Picked two scrollable sections with shared
   "how it works"/governance content — explicitly described as "almost a
   sub-journal," while staying under the single JAIGP brand.
5. **Visual direction**: a fuller stylistic departure (serif display type, an
   ink/paper palette, a hairline-rule editorial list) vs. extending the
   existing Tailwind-based identity. The former was built, shown, and
   explicitly rejected; the latter — described in detail below — is what
   shipped after several rounds of live iteration.
6. **Guarding against bypass abuse on revision**: an independent reviewer of
   this document (a fresh subagent, used as a pre-approval builder check)
   flagged that a purely badge-based bypass re-checked on every Stage-1 entry
   would make desk-rejection a no-op for this category, since a co-author's
   badge rarely changes between submission and resubmission. Two fixes were
   considered: (a) implement the bypass as a real, auto-generated
   `Endorsement` row, so the existing duplicate-endorser-blocking logic
   naturally prevents reuse; (b) gate bypass eligibility on the existing
   screening outcome, decided once at first submission. Picked (b) — it
   reuses an existing, already-trusted quality signal, requires less new
   plumbing, and was the direction given explicitly.
7. **Mitigating the transparency cost of a bypass that never expires**: once
   it was confirmed the bypass should keep firing across every revision
   round, the remaining risk is that repeated, unvetted revisions become
   invisible to readers. Considered (a) a technical limit anyway (e.g. cap
   the number of bypass-covered revisions before forcing a real endorsement)
   vs. (b) no technical limit, but make the paper's full revision history
   visible on its own page, so the community can see how many times, and
   when, a paper was revised. Picked (b), given explicitly — accountability
   through visibility rather than a hard rule, and it's a generally useful
   feature independent of this one category.

## Decided design

### Data model

- New column `Paper.publication_type`: `String`, not null, default
  `'ai_generated'`. A plain
  `ALTER TABLE papers ADD COLUMN publication_type VARCHAR(30) NOT NULL DEFAULT 'ai_generated'`
  correctly backfills every existing row with no ambiguity.
- Allowed values enforced at the application layer, not a DB `CHECK`
  constraint (so a future third type is a pure application change): for now,
  `{'ai_generated', 'ai_coauthored'}`.
- New column `Paper.coauthor_responsibility_accepted_at`: `DateTime`,
  nullable. Set once, at submission time, only for `ai_coauthored` papers —
  mirrors the existing `User.terms_accepted_at` pattern. Must be `NULL` for
  `ai_generated` papers (the statement doesn't apply to them) and non-null for
  every `ai_coauthored` paper, enforced in `routes/submit.py` application
  logic (consistent with how the existing `paper_details` governance rule is
  validated today — not a raw schema constraint).
- New column `Paper.coauthor_bypass_eligible`: `Boolean`, nullable, default
  `NULL`. Unused for `ai_generated` papers. For `ai_coauthored` papers, set
  exactly once — at the paper's original Stage 0→1 screening transition (see
  "Endorsement bypass" below) — and never recomputed afterward, even across a
  later desk-reject/revision cycle.
- `publication_type` is **immutable after submission** (confirmed): no admin
  correction path ships in v1. A genuine mis-click is rare enough to fix by
  hand in the database rather than build a UI/route for it.

### Submission flow (`routes/submit.py`, `templates/submit.html`)

- The submitter explicitly picks a publication type at the top of the submit
  form (a radio choice — "AI-Generated" / "AI Co-Authored"). Never inferred.
- The existing rule stays symmetric for both categories: 1-5 academic
  categories, ≥1 human author, ≥1 named AI author. (Confirmed: AI Co-Authored
  papers still require a named AI author — the "tool" vs. "co-author"
  distinction lives in how `ai_role` is described, not in whether AI is
  listed at all.)
- When `publication_type == 'ai_coauthored'`, the form additionally shows the
  responsibility-statement text with a required checkbox. Submission is
  rejected (same validation pattern as other `paper_details` checks) if it's
  unchecked. On successful submission, set
  `coauthor_responsibility_accepted_at = now()`.
- Exact statement wording is drafted by the builder and reviewed by Cesar
  before shipping — not fixed by this document.
- Daily submission cap (`daily_submission_limit`, `routes/submit.py`
  ~lines 46-47): tracked **independently per `publication_type`** (confirmed).
  The rate-limit query needs a `publication_type` filter added so hitting the
  cap on AI-Generated submissions doesn't block an AI Co-Authored one the same
  day, or vice versa.

### Screening gate on bypass eligibility (`services/screening.py`)

JAIGP already runs an AI screen on every submission as a quality/good-faith
filter (internally the "anti-quack filter") with three outcomes: `pass`,
`borderline` (today: soft-rejection email, paper deleted), and `reject`
(today: hard-rejection email, paper deleted, cooldown after repeated
offenses — see `_screen_paper`). This screen is reused, unchanged in
substance, for `ai_coauthored` submissions, but its outcome now also decides
bypass eligibility (confirmed):

- **`pass`** → `Paper.coauthor_bypass_eligible = True`. The paper proceeds
  exactly as today, and becomes a candidate for the endorsement bypass below.
- **`borderline`** → for `ai_coauthored` papers only, this stops being an
  automatic soft-rejection. The paper is kept (not deleted) and reaches
  Stage 1 normally, but with `coauthor_bypass_eligible = False`: it must get
  one genuine endorsement to reach Stage 2, exactly like an AI-Generated
  paper — the co-author's badge can never substitute for it. The author sees
  a polite, neutral message (never mentioning "screen," "filter," or "quack")
  explaining that the submission needs one community endorsement to move
  forward. Exact copy is drafted by the builder and reviewed by Cesar.
  `ai_generated` papers are unaffected — `borderline` keeps today's
  soft-rejection behavior for that category.
- **`reject`** → unchanged for both categories: hard-rejection email, paper
  deleted, cooldown logic as today. A confidently-flagged bad-faith
  submission isn't excused by having a co-author.
- `coauthor_bypass_eligible` is set once, at this Stage 0→1 transition, and
  is never recomputed — including after a later desk-reject back to Stage 1
  for revision (desk-reject doesn't re-run screening today). **Confirmed**:
  an eligible paper skips endorsement every time it passes through Stage 1,
  no matter how many revision rounds it goes through — the one-time
  combination of "cleared the quality screen" and "a human took
  responsibility for the content" is treated as durable for the paper's whole
  life, not just its first pass. The transparency trade-off this creates is
  addressed directly, not gated around: see "Paper history & revision
  timeline" below.

### Endorsement bypass (`services/stage_transition.py`, `services/governance.py`, `routes/endorsements.py`)

- New governed rule `coauthor_endorsement_bypass_min_badge`, default
  `'bronze'`, votable exactly like the existing `endorser_min_badge_{badge}`
  rules. Seeded as a new row in both dev and prod governance tables (manual,
  idempotent insert — existing rows untouched).
- New method `StageTransitionService.advance_to_endorsed_via_coauthorship(paper_id, db)`:
  for a Stage-1 paper with `publication_type == 'ai_coauthored'` and
  `coauthor_bypass_eligible == True`, checks whether *any* of its linked
  human authors (`PaperHumanAuthor` → `User`) has a badge at or above the
  governed threshold
  (`badges_at_or_above(get_rule_value('coauthor_endorsement_bypass_min_badge', db))`).
  If so, records the Stage 1 → 2 transition through the existing
  `_record_transition` helper, with `trigger_type='coauthor_endorsement'` and
  `triggered_by_user_id` set to the qualifying co-author's user id — same
  `StageHistory` audit trail as a normal endorsement, just a distinct trigger
  type. Papers with `coauthor_bypass_eligible == False` never take this path
  and always need a real endorsement, same as `ai_generated` papers.
- This check runs automatically the moment an eligible paper enters Stage 1
  (call it right after `advance_to_screened`), and is also folded into the
  existing `reevaluate_stage1_endorsements` sweep — so a co-author's later
  badge upgrade, or a governance-rule change to the bypass threshold, still
  unsticks an eligible paper, the same safety net normal endorsements already
  get. (The live part being re-checked is the co-author's *current* badge —
  eligibility itself, from the screening gate above, does not change.)
- Self-endorsement stays blocked for *normal* endorsements
  (`routes/endorsements.py`'s existing "authors cannot endorse their own
  papers" check is untouched) — the bypass is a separate, additional code
  path, not a relaxation of that rule.
- The existing "ai_review_ready" in-app notification (sent today when a paper
  reaches Stage 2 with no reachable author email) should fire for
  bypass-driven transitions too, since it's the same `_record_transition`
  call site — builder should verify this falls out naturally rather than
  needing new code.

### Paper history & revision timeline (`templates/paper.html`, `routes/papers.py`)

Confirmed: every paper's detail page should show its submission date, how
many times it's been revised, and a timeline of what happened at each step —
not just AI Co-Authored papers, since the underlying data already exists for
both categories and the accountability benefit applies equally to both. This
is also the direct answer to the transparency question raised by the
endorsement bypass never expiring (see "Approaches considered" above): a
reader can always see exactly how many bypass-covered revisions a paper went
through, even though the system itself doesn't gate on that count.

- The data already exists and needs no new table: `StageHistory` already
  records every stage transition (`from_stage`, `to_stage`, `trigger_type` —
  e.g. `submission`, `endorsement`, `coauthor_endorsement` (new, see above),
  `ai_review_complete`, `human_review_complete`, `editorial_accept` —
  `triggered_by_user_id`, `created_at`), and `Paper.review_cycle` already
  counts revision rounds (incremented in `desk_reject_to_stage1`). Today,
  `paper.html` doesn't render any of this — it's pure backend data with no
  UI today.
- Add a timeline section to `paper.html`, built from that paper's
  `StageHistory` rows in chronological order, each with a timestamp and a
  plain-language description of the event (not raw `trigger_type` strings —
  e.g. "Endorsed by a co-author (bronze badge)" rather than
  `coauthor_endorsement`). Surface `review_cycle` as a simple "revised N
  times" indicator.
- Exact visual layout/copy for the timeline is the builder's call — keep it
  in the existing visual language (no new typographic system), reviewed by
  Cesar before shipping.

### Homepage & browse (`routes/home.py`, `templates/home.html`, `routes/issues.py`/`templates/issues.html`, `routes/papers.py`/`templates/paper.html`)

- Homepage keeps, each shown once (not duplicated per category): masthead/nav
  (logo unchanged), hero (refreshed per "Visual direction" below), the
  Reviewer3 partnership blurb (real logo unchanged), the "How it works"
  explainer (with one added note on the "Endorse" step describing the
  co-author bypass), the governance CTA, and the closing statement.
- Below that, two sections — "AI-Generated Papers" and "AI Co-Authored
  Papers" (the latter carrying a "New" marker) — each with: one explanation
  paragraph, its own compact stage-tab bar with counts (same visual component
  as today's homepage pipeline tabs — All / Screened / Endorsed / AI Reviewed
  / Peer Reviewed / Accepted — scoped to that `publication_type`), a grid of
  recent/most-viewed paper cards (reusing the existing `paper_card.html`
  component, with a small sentence-case type badge added alongside its
  existing stage-badge overlay), and a "Submit an AI-Generated/Co-Authored
  Paper" button plus a "View all →" link.
- "View all" lands on a per-type version of today's full pipeline browser —
  i.e. `/issues` and the homepage's own tab-browsing logic gain a
  `publication_type` filter dimension. The interactive HTMX tab-switching
  behavior is unchanged, just scoped to one type at a time.
- The paper detail page (`paper.html`) gets a small type badge near the
  title — sentence case (not tracked-out ALL CAPS), color-coded: primary blue
  for AI-Generated, accent emerald for AI Co-Authored — consistent with the
  badges added to the homepage cards.
- The hero's call-to-action row becomes exactly two buttons: "Submit an
  AI-Generated Paper" (primary blue) and "Submit an AI Co-Authored Paper"
  (accent emerald). The previous Browse/Prompt buttons are removed from the
  hero (still reachable from the nav bar).

### Visual direction (scoped to the touchpoints this feature creates)

No new palette and no new typeface anywhere — same Inter font, same
`primary`/`secondary`/`accent` Tailwind tokens (`#2563eb` / `#1e293b` /
`#10b981`), same rounded-card-with-soft-shadow component language, same real
Reviewer3 and JAIGP logo assets (both were dropped once mid-iteration and
explicitly flagged as important to restore).

- **Hero**: a solid, low-opacity light wash background (`bg-primary/5`, with a
  matching `border-primary/10`) — not plain white, not a saturated fill, and
  not a dark one (both of the latter two were tried and rejected this
  session). `rounded-2xl`, `shadow-lg`. Headline bumped to
  `text-4xl md:text-5xl font-extrabold` with tighter tracking. One single,
  subtle fade-up entrance on page load, respecting
  `prefers-reduced-motion` — the only motion added anywhere on the page.
- Submit buttons get a small, neutral document/upload icon (deliberately not
  an "AI sparkle" icon — avoided as a generic AI-product cliché) and a gentle
  lift-on-hover.
- A thin horizontal rule between the CTA buttons and the two category-anchor
  pills, gradient from primary blue to accent emerald — the one place a
  gradient appears on the page, and it's structural (it represents the two
  categories converging in one journal), not decorative.
- Category badges/labels are sentence case everywhere, never tracked-out ALL
  CAPS (deliberately avoided — a common generic-AI-design tell).
- The approved reference is the final state of the Claude-artifact mockup
  iterated live with Cesar this session (multiple rounds — dark hero and a
  color-bloom shadow effect were both tried and explicitly rejected along the
  way; the low-opacity blue wash described above is the approved end state).

## What's left to the builder

- Exact governance-rule row content (description text, display order,
  section) for `coauthor_endorsement_bypass_min_badge` — follow the existing
  seed pattern used for other endorsement-related rules.
- Exact responsibility-statement copy — draft it, then get Cesar's review
  before shipping.
- Exact wording of the "needs one endorsement" message shown to authors of a
  `borderline`-screened `ai_coauthored` paper — draft it, then get Cesar's
  review. Must not name the screen or call it a filter.
- Exact migration SQL/script, following the project's established
  `ALTER TABLE ... ADD COLUMN IF NOT EXISTS` pattern, applied by hand to both
  dev and prod Postgres databases.
- Whether/how `services/screening.py`'s prompt self-description needs
  rewording so it doesn't inaccurately claim to screen only "AI-generated"
  work once `ai_coauthored` submissions also pass through the same screener.
  No functional change to the screening *prompt/criteria* is decided here —
  just make sure the text isn't misleading. Flag the proposed wording for
  Cesar's review rather than inventing new screening criteria unilaterally.
- Basic automated test coverage for the new endorsement-bypass path, the
  screening-gate eligibility logic (`pass`/`borderline`/`reject` ×
  `publication_type`), and the submission-category validation, given the
  codebase's current zero test coverage (see Constraints). Framework/location
  is the builder's call (`pytest`/`pytest-asyncio` are already pinned but
  unused).
- Any copy touch-ups needed on `templates/rules.html`, `about.html`,
  `terms.html` so the two-category framing reads accurately — a prior audit
  found these already say "AI-generated or AI-assisted," so likely minor.
- Exact event-type → plain-language label mapping for the revision timeline
  (e.g. `editorial_accept` → "Accepted"), and whether a compact version of
  it (e.g. a small "revised 2×" tag) also belongs on `paper_card.html` — the
  full timeline only needs to live on the paper's own page per this doc.
- Deployment sequencing: build and fully verify on dev first — including a
  real, live end-to-end test of the endorsement-bypass path, which (unlike
  the pure infra fix earlier this session) is a necessary, expected part of
  shipping this feature rather than an incidental side effect to avoid — then
  deploy to prod, commit, and push, per the project's established workflow.
