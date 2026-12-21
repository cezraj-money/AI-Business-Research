# Roadmap

Each phase ends with a check that must pass before the next one starts.

## Phase 0: Foundation (this session)
- [x] Folder structure, architecture, settings template, ignore rules

## Phase 1: Core code, offline
- [x] Package setup (`pyproject.toml`), tests, linting, type checks
- [x] Data models and SQLite database
- [x] Claim evaluation and confidence scoring (moved up from Phase 2)
- [x] Financial calculations (moved up from Phase 2)
- [x] Schema migrations (added in Phase 2)
- [ ] Settings loader, agent base class, automated secret scanning

**Done when:** a sample claim can be saved and traced to its source in a test, with no network access.

## Phase 2: Verification and finance first
- [x] Manual source entry
- [x] Tools to record human reviews and compare them with the rubric
- [ ] Calibrate the confidence rubric on real claims (needs 10 hand-collected, reviewed claims)
- [x] Compare low, base and high scenarios side by side

**Done when:** 10 hand-collected claims score the way a human reviewer expects.
`python -m research_core.cli calibrate` reports whether this has been met.

These come before automated collection, because more data is not useful until it can be judged.

## Phase 3: Model providers
- [ ] Common interface for Anthropic and OpenAI
- [ ] Spending limits, usage logging, a mock provider for tests

**Requires your approval:** API accounts and a monthly budget.

## Phase 4: Research integrations
- [ ] General web search
- [ ] YouTube Data API
- [ ] Reddit, only after commercial access is approved
- [ ] TikTok, only if a permitted route is found (see Architecture)

**Requires your approval:** each account and its terms.

## Phase 5: Orchestration and reports
- [ ] The five agents working through the shared database
- [ ] Ranked opportunity reports

## Phase 6: Execution support
- [ ] Test plans for the top opportunities, with budget caps and stop rules
- [ ] Record actual results and compare them with the estimates

## Later
- Niche agents (for example e-commerce or local services), PostgreSQL, scheduling, a dashboard, deployment

## Open decisions
- Target market and country
- Startup capital and weekly hours available
- Skills you already have, and business types to exclude
- Monthly research budget
- Whether this stays a personal tool or becomes a product for others
