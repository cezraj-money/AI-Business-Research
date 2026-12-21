"""FICTIONAL sample records for tests and the demo.

Every person, business, figure and web address here is invented. None of it is
market research. Addresses use the reserved `.invalid` domain.
"""

from datetime import UTC, datetime
from decimal import Decimal

from database import Repository

from .models import (
    Basis,
    BusinessOpportunity,
    EvidenceRecord,
    FinancialEstimate,
    Incentive,
    Method,
    Period,
    Record,
    Relationship,
    Reporter,
    ResearchSource,
    RevenueClaim,
    Scenario,
    SourceType,
    Stance,
)

AS_OF = datetime(2026, 12, 1, tzinfo=UTC)
CLAIM_IDS = (
    "fic-claim-verified",
    "fic-claim-self",
    "fic-claim-third",
    "fic-claim-marketing",
)


def _source(key: str, source_type: SourceType, **extra: object) -> ResearchSource:
    return ResearchSource.model_validate(
        {
            "id": f"fic-src-{key}",
            "title": f"[FICTIONAL] {key} source",
            "source_type": source_type,
            "platform": "fictional",
            "origin_key": f"fictional-{key}",
            "url": f"https://{key}.example.invalid/",
            "published_at": datetime(2026, 10, 1, tzinfo=UTC),
            "retrieved_at": AS_OF,
            "is_fictional": True,
            **extra,
        }
    )


def _claim(key: str, source: str, amount: str, **extra: object) -> RevenueClaim:
    return RevenueClaim.model_validate(
        {
            "id": f"fic-claim-{key}",
            "opportunity_id": "fic-opp",
            "source_id": f"fic-src-{source}",
            "text": f"[FICTIONAL] Invented claim of {amount} USD.",
            "claimant": f"[FICTIONAL] Example Studio ({key})",
            "reporter": Reporter.FIRST_PARTY,
            "amount": Decimal(amount),
            "is_fictional": True,
            **extra,
        }
    )


def records() -> list[Record]:
    """In an order that satisfies the database relationships."""
    detailed: dict[str, object] = {
        "basis": Basis.REVENUE,
        "period": Period.MONTH,
        "costs_disclosed": True,
        "hours_disclosed": True,
        "method_disclosed": True,
    }
    return [
        BusinessOpportunity(
            id="fic-opp",
            title="[FICTIONAL] AI product-description service",
            description="[FICTIONAL] Invented example used only for testing.",
            category="services",
            created_at=AS_OF,
            is_fictional=True,
        ),
        _source("interview", SourceType.OTHER),
        _source("auditor", SourceType.OFFICIAL_RECORD),
        _source("forum", SourceType.FORUM_POST),
        _source("article", SourceType.NEWS),
        _source("salespage", SourceType.MARKETING_PAGE, incentives=[Incentive.SELLS_COURSE]),
        _claim("verified", "interview", "4000", **detailed),
        _claim("self", "forum", "2500", **detailed),
        _claim("third", "article", "6000", reporter=Reporter.THIRD_PARTY, **detailed),
        _claim(
            "marketing",
            "salespage",
            "30000",
            guarantees_results=True,
            uses_urgency=True,
            requires_payment=True,
            presented_as_typical=True,
        ),
        EvidenceRecord(
            id="fic-ev-audit",
            claim_id="fic-claim-verified",
            source_id="fic-src-auditor",
            stance=Stance.SUPPORTS,
            method=Method.INDEPENDENT_AUDIT,
            relationship=Relationship.INDEPENDENT,
            summary="[FICTIONAL] Invented audit confirming monthly revenue.",
            confirmed_amount=Decimal(4100),
            confirmed_currency="USD",
            confirmed_basis=Basis.REVENUE,
            confirmed_period=Period.MONTH,
            added_at=AS_OF,
            is_fictional=True,
        ),
        EvidenceRecord(
            id="fic-ev-screenshot",
            claim_id="fic-claim-marketing",
            source_id="fic-src-salespage",
            stance=Stance.SUPPORTS,
            method=Method.SCREENSHOT,
            relationship=Relationship.CLAIMANT,
            summary="[FICTIONAL] Cropped dashboard image with no dates.",
            added_at=AS_OF,
            is_fictional=True,
        ),
        FinancialEstimate(
            id="fic-est-base",
            opportunity_id="fic-opp",
            scenario=Scenario.BASE,
            unit_price=Decimal(100),
            units_per_month=Decimal(20),
            variable_cost_per_unit=Decimal(10),
            platform_fee_rate=Decimal("0.05"),
            refund_rate=Decimal("0.05"),
            fixed_monthly_costs=Decimal(400),
            startup_costs=Decimal(1500),
            ramp_months=4,
            horizon_months=12,
            assumptions=["[FICTIONAL] All inputs are invented."],
            created_at=AS_OF,
        ),
    ]


def load(repo: Repository) -> None:
    with repo.transaction():
        for record in records():
            repo.add(record)
