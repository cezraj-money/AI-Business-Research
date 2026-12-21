from decimal import Decimal

import pytest

from research_core import samples
from research_core.evidence import evaluate_claim
from research_core.models import (
    Basis,
    Classification,
    EvidenceRecord,
    Method,
    Period,
    Relationship,
    ResearchSource,
    RevenueClaim,
    Stance,
)

BY_ID = {r.id: r for r in samples.records()}
SOURCES = {r.id: r for r in BY_ID.values() if isinstance(r, ResearchSource)}
CLAIM = BY_ID["fic-claim-verified"]
AUDIT = BY_ID["fic-ev-audit"]


def evaluate(claim=CLAIM, evidence=(AUDIT,), sources=SOURCES):
    return evaluate_claim(claim, list(evidence), sources, as_of=samples.AS_OF)


@pytest.mark.parametrize(
    "claim_id, expected",
    [
        ("fic-claim-verified", Classification.INDEPENDENTLY_VERIFIED),
        ("fic-claim-self", Classification.FIRST_PARTY_SELF_REPORTED),
        ("fic-claim-third", Classification.THIRD_PARTY_REPORTED),
        ("fic-claim-marketing", Classification.UNSUPPORTED_MARKETING),
    ],
)
def test_the_four_classifications(claim_id, expected):
    claim = BY_ID[claim_id]
    evidence = [
        r for r in BY_ID.values() if isinstance(r, EvidenceRecord) and r.claim_id == claim_id
    ]
    assert isinstance(claim, RevenueClaim)
    assert evaluate(claim, evidence).classification is expected


def test_verified_score_matches_hand_calculation():
    # 35 quality + 10 one source + 15 specificity + 10 recency + 10 first party
    assert evaluate().score == 80


@pytest.mark.parametrize(
    "change",
    [
        {"relationship": Relationship.CLAIMANT},
        {"relationship": Relationship.AFFILIATED},
        {"relationship": Relationship.UNKNOWN},
        {"method": Method.SCREENSHOT},
        {"method": Method.THIRD_PARTY_REPORT},
        {"source_id": "fic-src-interview"},  # same origin as the claim
        {"source_id": "fic-src-salespage"},  # source sells something
        {"confirmed_basis": Basis.PROFIT},
        {"confirmed_period": Period.YEAR},
        {"confirmed_currency": "EUR"},
        {"stance": Stance.CONTEXT},
    ],
)
def test_weak_or_mismatched_evidence_does_not_verify(change):
    result = evaluate(evidence=[AUDIT.model_copy(update=change)])
    assert result.classification is not Classification.INDEPENDENTLY_VERIFIED


def test_evidence_without_a_figure_does_not_verify():
    bare = AUDIT.model_copy(
        update=dict.fromkeys(
            ("confirmed_amount", "confirmed_currency", "confirmed_basis", "confirmed_period")
        )
    )
    result = evaluate(evidence=[bare])
    assert result.classification is Classification.FIRST_PARTY_SELF_REPORTED


@pytest.mark.parametrize("amount, verified", [("4305", True), ("4305.01", False)])
def test_five_percent_tolerance(amount, verified):
    result = evaluate(CLAIM.model_copy(update={"amount": Decimal(amount)}))
    assert (result.classification is Classification.INDEPENDENTLY_VERIFIED) is verified


def test_inflated_amount_is_disputed_and_capped():
    result = evaluate(CLAIM.model_copy(update={"amount": Decimal(9000)}))
    assert result.disputed and result.score <= 30
    assert "claimed_exceeds_confirmed" in result.red_flags


def test_revenue_passed_off_as_profit_is_flagged():
    result = evaluate(CLAIM.model_copy(update={"basis": Basis.PROFIT}))
    assert result.disputed
    assert "revenue_presented_as_profit" in result.red_flags


def test_strong_contradiction_overrides_support():
    against = AUDIT.model_copy(update={"id": "against", "stance": Stance.CONTRADICTS})
    result = evaluate(evidence=[AUDIT, against])
    assert result.disputed
    assert result.classification is not Classification.INDEPENDENTLY_VERIFIED


def test_reposts_count_as_one_source():
    repost = SOURCES["fic-src-auditor"].model_copy(update={"id": "repost"})
    copy = AUDIT.model_copy(update={"id": "copy", "source_id": "repost"})
    result = evaluate(evidence=[AUDIT, copy], sources={**SOURCES, "repost": repost})
    assert result.components["independent_sources"] == 10


def test_evidence_for_another_claim_is_refused():
    with pytest.raises(ValueError):
        evaluate(BY_ID["fic-claim-self"], [AUDIT])


def test_self_interested_source_cannot_earn_audit_points():
    result = evaluate(evidence=[AUDIT.model_copy(update={"source_id": "fic-src-salespage"})])
    assert result.components["evidence_quality"] == 8
