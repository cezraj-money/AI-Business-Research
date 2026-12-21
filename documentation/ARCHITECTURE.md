# Architecture

Design document. The data models, database, claim evaluation, finance calculations (sections 4 to 6) and manual entry commands are implemented. The rest is planned.

## 1. Overview

```
 Outside services (web, YouTube, Reddit, TikTok)
                    |
             integrations/        adapters: permissions, rate limits, retention
                    |
    workflows/  --> agents/ <--> model providers (Anthropic, OpenAI)
                    |
                database/         shared research store
                    |
                 reports/  -->  human review and approval
```

Python is the main language.

## 2. Agents

Agents do not call each other. They read from and write to the shared database, and a workflow decides what runs next.

| Agent | Reads | Writes |
|---|---|---|
| discovery | goals, constraints | opportunities, sources |
| social_research | opportunities | sources, claims, evidence |
| verification | claims, evidence | evidence, scores, red flags |
| financial_analysis | opportunities, scored claims | financial models |
| strategy | all of the above | rankings, plans |

Common contract (planned):

```python
class Agent(Protocol):
    name: str
    def run(self, task: Task, context: ResearchContext) -> AgentResult: ...
```

`ResearchContext` is the only route to data, models and integrations, so each can be replaced by a test double.

**Adding an agent:** create `agents/<name>/`, implement the contract, declare what it reads and writes, add it to settings and to a workflow. Existing agents do not change.

## 3. Workflow

`discovery -> social_research -> verification -> financial_analysis -> strategy -> human review`

- Verification can send work back for more evidence, with a retry limit.
- Each run has an ID, a budget cap and a log, and can resume after a failure.

## 4. Research database

SQLite first, PostgreSQL if concurrency requires it. All access goes through one data layer.

Tables: `opportunities`, `sources`, `claims`, `evidence`, `financial_estimates`, `confidence_scores`, `human_reviews`. See `database/schema.sql` and `database/migrations/`. Older database files are upgraded when opened. A `runs` table for agent activity is planned.

Rules:
- Every claim has a source. Records will carry a run ID once agents exist.
- Scores, human reviews and financial estimates are added, never overwritten, so history stays visible.
- Sources past `expires_at` are refreshed or deleted. Deletion requests remove content and anything copied from it.

## 5. Detecting unsupported income claims

**Red flags**
- Guaranteed, "passive" or effortless income
- Revenue presented as profit, or no costs, time period or hours stated
- Only screenshots as proof
- The source earns from the reader: course, coaching, affiliate link, paid group
- Urgency or limited spots
- One best-case result presented as typical
- Payment required up front to learn the method, or earnings tied to recruiting

**Confidence score (starting rubric, to be calibrated)**

| Factor | Points |
|---|---|
| Quality of evidence (audited or public filings high, screenshots low) | 0-35 |
| Independent sources (reposts of one origin count once) | 0-25 |
| Specificity: costs, period, hours, method | 0-15 |
| Recency | 0-10 |
| Freedom from conflicts of interest | 0-15 |

Each red flag subtracts points, with a floor of 0. Contradicting evidence is always shown.

**Classifications:** `independently_verified`, `first_party_self_reported`, `third_party_reported`, `unsupported_marketing`, plus a `disputed` flag. Caps and penalties are defined in `research_core/evidence.py`.

The score measures how well a claim is supported, not the chance that you will earn that amount. A high score needs evidence; a model's opinion does not count as evidence.

**Calibration:** a person reviews each claim without seeing the software's score. `calibrate` compares the latest review of each claim with the rubric, scored as of the review date. The check passes when at least 10 real claims are reviewed and all agree on classification, disputed status and score (within 10 points). Fictional claims never count, and reviews older than the claim's newest evidence are left out. The command never changes the rubric.

## 6. Financial analysis

Python code does the arithmetic. Models may suggest inputs, which are labeled as assumptions until evidence backs them.

- Revenue = price x units sold, over a stated period
- Expenses = fixed + variable (including API fees, tools, ads, platform fees, refunds)
- Operating profit = revenue - expenses
- Profit margin = operating profit / revenue (undefined when revenue is 0)
- Startup capital = one-time costs + cash needed to cover losses until break-even

Each opportunity gets low, base and high scenarios. Owner hours are reported, with an optional hourly cost. Taxes are excluded and labeled as such. Use `Decimal` for money.

## 7. Model providers

One interface in `integrations/` with Anthropic and OpenAI adapters. Model names live in settings. Calls are refused unless `allow_network`, `allow_paid_api_calls`, the provider's `enabled` flag and remaining budget all permit them. A mock provider is the default for tests.

## 8. Research integrations

Access rules as checked on 2026-12-21. Recheck the official terms before building each one.

| Source | Plan | Constraint |
|---|---|---|
| Web | Search API plus page fetching | Respect site terms and robots.txt |
| YouTube | Official Data API | No scraping. Much stored API data must be refreshed or deleted within 30 days. Derived metrics are restricted. |
| Reddit | Official API | Commercial use needs a separate agreement. Also restricts retention and model training. |
| TikTok | Links entered by hand | The Research API is not open to commercial users. Other official routes need evaluation. |

Consequences:
- Do not build scores from YouTube API statistics without checking the derived-metrics policy.
- Check whether each platform's terms allow sending its content to a model provider.
- The platform must still work if Reddit or TikTok is never available.

Sources:
- https://developers.tiktok.com/docs/en/research-api-faq
- https://developers.google.com/youtube/terms/developer-policies
- https://www.redditapis.com/blogs/reddit-api-commercial-use-licensing-explained-2026 (third party, not Reddit; confirm against Reddit's own terms)

## 9. Security

- Secrets come from environment variables, later a secret manager. Never log them.
- Collected content is untrusted. It may contain instructions aimed at the model, so pass it as data, give research agents no spending or publishing tools, and validate model output.
- Fetcher must block local and private network addresses, and limit size and time.
- Use parameterized SQL.
- Collect the minimum personal data.
- Pin dependencies and scan for secrets before each commit.

## 10. Planned layout inside folders

- `agents/<name>/`: `agent.py`, `prompts/`
- `agents/base.py`: shared contract
- `integrations/models/`, `integrations/sources/`
- `workflows/`: pipeline definitions
- `database/`: `schema`, `migrations`, `repository.py`
- `research_core/`: shared models and analysis
- `tests/`
