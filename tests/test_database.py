import sqlite3
from datetime import timedelta
from decimal import Decimal

import pytest

from database import Repository
from research_core import samples
from research_core.models import BusinessOpportunity, ResearchSource, RevenueClaim
from research_core.scoring import score_claim


def test_every_record_round_trips(repo):
    for record in samples.records():
        assert repo.get(type(record), record.id) == record


def test_data_survives_reopening_a_file(tmp_path):
    path = tmp_path / "data" / "research.db"
    with Repository(path) as repo:
        samples.load(repo)
    with Repository(path) as repo:
        claim = repo.get(RevenueClaim, "fic-claim-self")
        assert claim.amount == Decimal(2500)
        assert repo.get(ResearchSource, claim.source_id).platform == "fictional"


def test_claim_needs_existing_parents(repo):
    claim = repo.get(RevenueClaim, "fic-claim-self")
    orphan = claim.model_copy(update={"id": "x", "source_id": "missing"})
    with pytest.raises(sqlite3.IntegrityError):
        repo.add(orphan)


def test_real_and_fictional_records_cannot_mix(repo):
    claim = repo.get(RevenueClaim, "fic-claim-self")
    with pytest.raises(ValueError, match="fictional"):
        repo.add(claim.model_copy(update={"id": "real", "is_fictional": False}))


def test_failed_transaction_saves_nothing():
    with Repository() as repo:
        item = BusinessOpportunity(title="t", description="d", category="c")
        with pytest.raises(sqlite3.IntegrityError), repo.transaction():
            repo.add(item)
            repo.add(item)  # duplicate
        with pytest.raises(KeyError):
            repo.get(BusinessOpportunity, item.id)


def test_text_that_looks_like_sql_is_stored_as_text(repo):
    title = "x'); DROP TABLE claims; --"
    item = BusinessOpportunity(title=title, description="d", category="c")
    repo.add(item)
    assert repo.get(BusinessOpportunity, item.id).title == title
    assert repo.get(RevenueClaim, "fic-claim-self")


def test_scores_are_history_and_cannot_be_edited(repo):
    score_claim(repo, "fic-claim-self", as_of=samples.AS_OF)
    score_claim(repo, "fic-claim-self", as_of=samples.AS_OF + timedelta(days=400))
    first, second = repo.scores_for_claim("fic-claim-self")
    assert first.score > second.score  # the claim has aged
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        repo._db.execute("UPDATE confidence_scores SET score = 100")


def test_deleting_evidence_source_removes_scores_that_used_it(repo):
    score_claim(repo, "fic-claim-verified", as_of=samples.AS_OF)
    repo.delete_source("fic-src-auditor")
    assert repo.evidence_for_claim("fic-claim-verified") == []
    assert repo.scores_for_claim("fic-claim-verified") == []
    assert repo.get(RevenueClaim, "fic-claim-verified")


def test_expired_sources_are_purged_with_their_claims(repo):
    old = repo.get(ResearchSource, "fic-src-forum")
    expiring = old.model_copy(update={"id": "temp", "expires_at": samples.AS_OF})
    repo.add(expiring)
    claim = repo.get(RevenueClaim, "fic-claim-self")
    repo.add(claim.model_copy(update={"id": "temp-claim", "source_id": "temp"}))
    assert repo.purge_expired_sources(samples.AS_OF - timedelta(seconds=1)) == 0
    assert repo.purge_expired_sources(samples.AS_OF) == 1
    with pytest.raises(KeyError):
        repo.get(RevenueClaim, "temp-claim")


def test_unknown_schema_version_is_refused(tmp_path):
    path = tmp_path / "newer.db"
    db = sqlite3.connect(path)
    db.execute("PRAGMA user_version = 99")
    db.close()
    with pytest.raises(RuntimeError):
        Repository(path)
