from datetime import timedelta
from decimal import Decimal

import pytest

from database import Repository
from research_core import samples
from research_core.calibration import calibrate
from research_core.models import Classification, HumanReview, RevenueClaim, Scenario
from research_core.scenarios import compare_scenarios
from tests.test_finance import estimate

# The "real" records here are sample records relabelled inside a temporary database.
SELF_SCORE = 35  # 15 specificity + 10 recency + 10 first party


def review(claim_id, score=SELF_SCORE, **changes):
    values = {
        "claim_id": claim_id,
        "reviewer": "Tester",
        "expected_classification": Classification.FIRST_PARTY_SELF_REPORTED,
        "expected_score": score,
        "reviewed_at": samples.AS_OF,
    }
    return HumanReview.model_validate({**values, **changes})


@pytest.fixture
def ten():
    """Ten unverified first-party claims labelled real, each with a matching review."""
    by_id = {r.id: r for r in samples.records()}
    real = {"is_fictional": False}
    with Repository() as repo:
        repo.add(by_id["fic-opp"].model_copy(update=real))
        repo.add(by_id["fic-src-forum"].model_copy(update=real))
        for i in range(10):
            repo.add(by_id["fic-claim-self"].model_copy(update={"id": f"c{i}", **real}))
            repo.add(review(f"c{i}"))
        yield repo


def test_ten_matching_claims_pass(ten):
    report = calibrate(ten)
    assert report.passed
    assert report.mean_absolute_error == 0


@pytest.mark.parametrize(
    "changes, agrees",
    [
        ({"score": SELF_SCORE - 10}, True),
        ({"score": SELF_SCORE - 11}, False),
        ({"score": SELF_SCORE + 11}, False),
        ({"expected_classification": Classification.THIRD_PARTY_REPORTED}, False),
        ({"expected_disputed": True}, False),
    ],
)
def test_latest_review_decides_and_one_miss_fails(ten, changes, agrees):
    ten.add(review("c0", **changes))
    assert calibrate(ten).passed is agrees


def test_bias_shows_direction(ten):
    ten.add(review("c0", 15))
    assert calibrate(ten).bias == Decimal("2.0")


def test_nine_claims_are_not_enough(ten):
    claim = ten.get(RevenueClaim, "c0")
    report = calibrate(ten)
    assert len(report.comparisons) == 10
    ten._db.execute("DELETE FROM claims WHERE id = ?", (claim.id,))
    assert not calibrate(ten).passed


def test_fictional_claims_never_count(repo):
    repo.add(review("fic-claim-self"))
    assert calibrate(repo).comparisons == []
    report = calibrate(repo, fictional=True)
    assert report.agreeing == 1 and not report.passed
    assert len(report.unreviewed) == 3


def test_new_evidence_makes_a_review_outdated(repo):
    repo.add(review("fic-claim-verified", reviewed_at=samples.AS_OF - timedelta(days=1)))
    report = calibrate(repo, fictional=True)
    assert [c.id for c in report.outdated] == ["fic-claim-verified"]


def test_calibrating_does_not_add_scores(repo):
    repo.add(review("fic-claim-self"))
    calibrate(repo, fictional=True)
    assert repo.scores_for_claim("fic-claim-self") == []


def three(**high):
    return [
        estimate(scenario=Scenario.HIGH, units_per_month=Decimal(40), **high),
        estimate(scenario=Scenario.LOW, units_per_month=Decimal(5)),
        estimate(scenario=Scenario.BASE),
    ]


def test_scenarios_are_ordered_and_calculated():
    comparison = compare_scenarios(three())
    assert list(comparison.results) == [Scenario.LOW, Scenario.BASE, Scenario.HIGH]
    # 80 kept per sale, less 400 fixed
    profits = [r.steady_state.net_profit for r in comparison.results.values()]
    assert profits == [Decimal(0), Decimal(1200), Decimal(2800)]
    assert comparison.warnings == []


def test_newest_estimate_of_a_scenario_is_used():
    newer = estimate(scenario=Scenario.BASE, units_per_month=Decimal(30))
    chosen = compare_scenarios([*three(), newer]).estimates[Scenario.BASE]
    assert chosen == newer


def test_scenario_problems_are_reported():
    with pytest.raises(ValueError, match="currencies"):
        compare_scenarios(three(currency="EUR"))
    warnings = compare_scenarios(three(horizon_months=6, unit_price=Decimal(1))).warnings
    assert len(warnings) == 2
