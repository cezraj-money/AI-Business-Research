"""Connects stored records to the evaluator."""

from datetime import datetime

from database import Repository

from .evidence import evaluate_claim
from .models import ConfidenceScore, ResearchSource, RevenueClaim


def evaluate_stored(repo: Repository, claim_id: str, *, as_of: datetime) -> ConfidenceScore:
    """Evaluate a stored claim without saving the result."""
    claim = repo.get(RevenueClaim, claim_id)
    evidence = repo.evidence_for_claim(claim_id)
    source_ids = {claim.source_id, *(e.source_id for e in evidence)}
    sources = {i: repo.get(ResearchSource, i) for i in source_ids}
    return evaluate_claim(claim, evidence, sources, as_of=as_of)


def score_claim(repo: Repository, claim_id: str, *, as_of: datetime) -> ConfidenceScore:
    """Evaluate a stored claim and add the result to its score history."""
    score = evaluate_stored(repo, claim_id, as_of=as_of)
    repo.add(score)
    return score
