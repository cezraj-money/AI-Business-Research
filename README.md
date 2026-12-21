# AI Business Research

An AI Business Research and Opportunity Intelligence platform. It finds legitimate, profitable ways to make money using AI, checks them against real-world evidence and, later, helps execute the strongest ones.

## Status

**Phase 1.** Data models, a local SQLite database, claim evaluation and financial analysis work offline. The five agents, model providers and research integrations are not built.

## Principles

1. **Evidence before opinion.** Every finding traces to a source and a retrieval date.
2. **Claims are not facts.** Income claims stay unverified until evidence supports them.
3. **Show the math.** Profit estimates list their assumptions and ranges.
4. **Permitted access only.** Use official APIs and follow each platform's terms.
5. **Humans decide.** Agents recommend. A person approves any spending, publishing or outreach.
6. **Secrets stay out of code.** Keys come from environment variables or a secret manager.

## Agents

| Agent | Job |
|---|---|
| Discovery | Finds candidate opportunities |
| Social research | Collects firsthand reports and complaints |
| Verification | Tests claims and scores confidence |
| Financial analysis | Models revenue, costs, margin and startup capital |
| Strategy | Ranks opportunities and drafts execution plans |

## Layout

```
AI-Business-Research/
├── research_core/   models, evidence evaluation, finance, fictional samples
├── database/        SQLite schema and data access
├── tests/           pytest suite
├── agents/          one folder per agent (empty)
├── integrations/    adapters for outside services (empty)
├── workflows/       agent run order (empty)
├── reports/         generated reports, not committed (empty)
├── documentation/   design documents
└── config/          settings template (not read by any code yet)
```

## Installation

You need Python 3.12 or newer. Run these from the project folder.

macOS or Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

Windows PowerShell:

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
```

`pip install` downloads packages, so it needs internet access once. The software itself runs offline and needs no accounts or keys.

## Testing

```bash
pytest                 # test suite; network connections are blocked during tests
ruff check .           # lint
mypy                   # type check
python -m research_core   # demo with FICTIONAL data, held in memory
```

## Using it

```python
from datetime import UTC, datetime

from database import Repository
from research_core import samples
from research_core.scoring import score_claim

with Repository("database/data/demo.db") as repo:  # ignored by Git
    samples.load(repo)  # FICTIONAL records; load once per database file
    score = score_claim(repo, "fic-claim-self", as_of=datetime.now(UTC))
    print(score.score, score.classification, score.red_flags)
```

Keep fictional data in its own database file, apart from real research.

## How to read a score

| Classification | Meaning | Score cap |
|---|---|---|
| `independently_verified` | An audit, filing or platform record from an unrelated source confirms the figure, within 5% | 100 |
| `third_party_reported` | Someone other than the earner reports it, without verification | 60 |
| `first_party_self_reported` | The earner reports it, without verification | 50 |
| `unsupported_marketing` | Promotional and not verified | 25 |

A claim that strong independent evidence conflicts with is marked disputed and capped at 30.

The software relies on what you enter. It cannot tell whether an audit or filing is genuine, so check the document before recording its `method` and `relationship`. The point values are a first draft and have not been tested against real claims.

Financial results are estimates from your inputs. Sales ramp linearly, tax applies only to profitable months, refunded sales keep their costs, and payment timing is ignored.

## Documents

- [Architecture](documentation/ARCHITECTURE.md)
- [Roadmap](ROADMAP.md)

## Note

Research output is decision support. It is not financial, legal or tax advice, and it does not guarantee income.
