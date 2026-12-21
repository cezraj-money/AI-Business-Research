"""Rule-based evaluation of revenue claims.

This judges how well a claim is supported by the records entered. It cannot itself
confirm that a document is genuine. The point values are an uncalibrated first draft.
"""

from collections.abc import Mapping, Sequence
from datetime import datetime
from decimal import Decimal

from .models import (
    Basis,
    Classification,
    ConfidenceScore,
    EvidenceRecord,
    Incentive,
    Method,
    Period,
    Relationship,
    Reporter,
    ResearchSource,
    RevenueClaim,
    SourceType,
    Stance,
)

RUBRIC_VERSION = "1"
TOLERANCE = Decimal("1.05")  # a claim may exceed the confirmed figure by up to 5%
FLAG_PENALTY = 5

VERIFYING_METHODS = {Method.INDEPENDENT_AUDIT, Method.OFFICIAL_FILING, Method.PLATFORM_RECORD}
QUALITY_POINTS = {
    Method.INDEPENDENT_AUDIT: 35,
    Method.OFFICIAL_FILING: 35,
    Method.PLATFORM_RECORD: 30,
    Method.THIRD_PARTY_REPORT: 15,
    Method.SCREENSHOT: 8,
    Method.SELF_STATEMENT: 5,
    Method.MARKETING_MATERIAL: 0,
}
SCORE_CAPS = {
    Classification.INDEPENDENTLY_VERIFIED: 100,
    Classification.THIRD_PARTY_REPORTED: 60,
    Classification.FIRST_PARTY_SELF_REPORTED: 50,
    Classification.UNSUPPORTED_MARKETING: 25,
}
DISPUTED_CAP = 30
# These flags cost points. Missing details are already reflected in the specificity score.
PENALIZED_FLAGS = {
    "guarantees_results",
    "uses_urgency",
    "requires_payment",
    "presented_as_typical",
    "screenshot_only",
    "claimed_exceeds_confirmed",
    "revenue_presented_as_profit",
    "contradicting_evidence",
}


def evaluate_claim(
    claim: RevenueClaim,
    evidence: Sequence[EvidenceRecord],
    sources: Mapping[str, ResearchSource],
    *,
    as_of: datetime,
) -> ConfidenceScore:
    """Score one claim. `sources` must include the claim's and every evidence source."""
    if any(e.claim_id != claim.id for e in evidence):
        raise ValueError("evidence belongs to a different claim")
    origin = sources[claim.source_id]
    supporting = [e for e in evidence if e.stance is Stance.SUPPORTS]

    def is_independent(item: EvidenceRecord) -> bool:
        source = sources[item.source_id]
        return (
            item.relationship is Relationship.INDEPENDENT
            and source.origin_key != origin.origin_key
            and not source.incentives
        )

    def comparable(item: EvidenceRecord) -> bool:
        return (
            item.confirmed_amount is not None
            and item.confirmed_currency == claim.currency
            and item.confirmed_period is claim.period
            and claim.period is not Period.UNSPECIFIED
        )

    strong = [e for e in evidence if e.method in VERIFYING_METHODS and is_independent(e)]

    def over_limit(item: EvidenceRecord) -> bool:
        confirmed_amount = item.confirmed_amount
        return confirmed_amount is not None and claim.amount > confirmed_amount * TOLERANCE

    exceeds = any(
        comparable(e) and e.confirmed_basis is claim.basis and over_limit(e) for e in strong
    )
    # Evidence shows the figure is revenue, but it was claimed as profit.
    mislabeled = claim.basis is Basis.PROFIT and any(
        comparable(e) and e.confirmed_basis is Basis.REVENUE for e in strong
    )
    strong_contradiction = any(e.stance is Stance.CONTRADICTS for e in strong)
    disputed = exceeds or mislabeled or strong_contradiction

    confirmed = claim.basis is not Basis.UNSPECIFIED and any(
        e.stance is Stance.SUPPORTS
        and comparable(e)
        and e.confirmed_basis is claim.basis
        and not over_limit(e)
        for e in strong
    )
    promotional = (
        origin.source_type is SourceType.MARKETING_PAGE
        or bool(origin.incentives)
        or claim.guarantees_results
        or claim.uses_urgency
        or claim.requires_payment
    )

    if confirmed and not disputed:
        classification = Classification.INDEPENDENTLY_VERIFIED
    elif promotional:
        classification = Classification.UNSUPPORTED_MARKETING
    elif claim.reporter is Reporter.FIRST_PARTY:
        classification = Classification.FIRST_PARTY_SELF_REPORTED
    else:
        classification = Classification.THIRD_PARTY_REPORTED

    sells = set(origin.incentives) - {Incentive.SPONSORED}
    checks = {
        "guarantees_results": claim.guarantees_results,
        "uses_urgency": claim.uses_urgency,
        "requires_payment": claim.requires_payment,
        "presented_as_typical": claim.presented_as_typical,
        "source_sells_to_reader": bool(sells),
        "sponsored_source": Incentive.SPONSORED in origin.incentives,
        "revenue_or_profit_unclear": claim.basis is Basis.UNSPECIFIED,
        "no_time_period": claim.period is Period.UNSPECIFIED,
        "no_costs_disclosed": not claim.costs_disclosed,
        "no_hours_disclosed": not claim.hours_disclosed,
        "screenshot_only": bool(supporting)
        and all(e.method is Method.SCREENSHOT for e in supporting),
        "claimed_exceeds_confirmed": exceeds,
        "revenue_presented_as_profit": mislabeled,
        "contradicting_evidence": any(e.stance is Stance.CONTRADICTS for e in evidence),
    }
    red_flags = [name for name, present in checks.items() if present]

    quality = 0
    for item in supporting:
        points = QUALITY_POINTS[item.method]
        if not is_independent(item):
            points = min(points, QUALITY_POINTS[Method.SCREENSHOT])
        quality = max(quality, points)

    independent_origins = {sources[e.source_id].origin_key for e in supporting if is_independent(e)}
    published = origin.published_at
    age = (as_of - published).days if published else None
    if age is None or age < 0:
        recency = 0
    else:
        recency = 10 if age <= 180 else 6 if age <= 365 else 3 if age <= 730 else 0

    if origin.incentives:
        no_conflict = 0
    else:
        no_conflict = 10 if claim.reporter is Reporter.FIRST_PARTY else 15

    components = {
        "evidence_quality": quality,
        "independent_sources": (0, 10, 18, 25)[min(len(independent_origins), 3)],
        "specificity": 4 * (claim.basis is not Basis.UNSPECIFIED)
        + 3 * (claim.period is not Period.UNSPECIFIED)
        + 4 * claim.costs_disclosed
        + 2 * claim.hours_disclosed
        + 2 * claim.method_disclosed,
        "recency": recency,
        "freedom_from_conflicts": no_conflict,
    }
    penalty = FLAG_PENALTY * len(PENALIZED_FLAGS.intersection(red_flags))
    cap = SCORE_CAPS[classification]
    if disputed:
        cap = min(cap, DISPUTED_CAP)
    score = min(cap, max(0, sum(components.values()) - penalty))

    reasons = [
        f"Classified as {classification.value}.",
        f"Component total {sum(components.values())}, red flag penalty {penalty}, cap {cap}.",
    ]
    if disputed:
        reasons.append("Strong independent evidence conflicts with the claim.")
    if not evidence:
        reasons.append("No evidence records.")

    return ConfidenceScore(
        claim_id=claim.id,
        rubric_version=RUBRIC_VERSION,
        classification=classification,
        disputed=disputed,
        score=score,
        components=components,
        red_flags=red_flags,
        reasons=reasons,
        scored_at=as_of,
    )
