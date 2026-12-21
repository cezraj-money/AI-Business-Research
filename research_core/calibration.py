"""Compares the rubric with human reviews. It reports; it never changes the rubric."""

from collections.abc import Sequence
from decimal import Decimal

from pydantic import BaseModel, ConfigDict

from database import Repository

from .models import ConfidenceScore, HumanReview, RevenueClaim
from .scoring import evaluate_stored

REQUIRED_CLAIMS = 10
SCORE_TOLERANCE = 10  # points either side of the reviewer's score that count as agreement


class Comparison(BaseModel):
    model_config = ConfigDict(frozen=True)

    claim: RevenueClaim
    review: HumanReview
    result: ConfidenceScore

    @property
    def difference(self) -> int:
        """Positive when the software is more generous than the reviewer."""
        return self.result.score - self.review.expected_score

    @property
    def disagreements(self) -> list[str]:
        checks = {
            "score": abs(self.difference) > SCORE_TOLERANCE,
            "classification": self.result.classification is not self.review.expected_classification,
            "disputed": self.result.disputed is not self.review.expected_disputed,
        }
        return [name for name, differs in checks.items() if differs]


class CalibrationReport(BaseModel):
    model_config = ConfigDict(frozen=True)

    fictional: bool
    comparisons: list[Comparison]
    unreviewed: list[RevenueClaim]
    outdated: list[RevenueClaim]  # evidence was added after the latest review

    @property
    def agreeing(self) -> int:
        return sum(not c.disagreements for c in self.comparisons)

    @property
    def mean_absolute_error(self) -> Decimal | None:
        return _mean([abs(c.difference) for c in self.comparisons])

    @property
    def bias(self) -> Decimal | None:
        return _mean([c.difference for c in self.comparisons])

    @property
    def passed(self) -> bool:
        """The Phase 2 check: enough real claims, and every one scores as expected."""
        return (
            not self.fictional
            and len(self.comparisons) >= REQUIRED_CLAIMS
            and self.agreeing == len(self.comparisons)
        )


def _mean(values: Sequence[int]) -> Decimal | None:
    return (Decimal(sum(values)) / len(values)).quantize(Decimal("0.1")) if values else None


def calibrate(repo: Repository, *, fictional: bool = False) -> CalibrationReport:
    """Use the latest review of each claim. Real and fictional claims are never combined."""
    latest = {review.claim_id: review for review in repo.all(HumanReview)}
    comparisons, unreviewed, outdated = [], [], []
    for claim in repo.all(RevenueClaim):
        if claim.is_fictional != fictional:
            continue
        review = latest.get(claim.id)
        if review is None:
            unreviewed.append(claim)
        elif any(e.added_at > review.reviewed_at for e in repo.evidence_for_claim(claim.id)):
            outdated.append(claim)
        else:
            # Score as of the review, so a claim does not drift from it just by ageing.
            result = evaluate_stored(repo, claim.id, as_of=review.reviewed_at)
            comparisons.append(Comparison(claim=claim, review=review, result=result))
    return CalibrationReport(
        fictional=fictional, comparisons=comparisons, unreviewed=unreviewed, outdated=outdated
    )
