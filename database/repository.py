"""The only code that runs SQL. All values are passed as parameters."""

import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import TypeVar

from research_core.models import (
    BusinessOpportunity,
    ConfidenceScore,
    EvidenceRecord,
    FinancialEstimate,
    Record,
    ResearchSource,
    RevenueClaim,
)

SCHEMA_VERSION = 1
SCHEMA_PATH = Path(__file__).with_name("schema.sql")

TABLES: dict[type[Record], str] = {
    BusinessOpportunity: "opportunities",
    ResearchSource: "sources",
    RevenueClaim: "claims",
    EvidenceRecord: "evidence",
    FinancialEstimate: "financial_estimates",
    ConfidenceScore: "confidence_scores",
}
JSON_COLUMNS = {"incentives", "assumptions", "components", "red_flags", "reasons"}

R = TypeVar("R", bound=Record)


class Repository:
    def __init__(self, path: str | Path = ":memory:") -> None:
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(path)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA foreign_keys = ON")
        self._db.execute("PRAGMA secure_delete = ON")
        version = self._db.execute("PRAGMA user_version").fetchone()[0]
        if version == 0:
            self._db.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
        elif version != SCHEMA_VERSION:
            self._db.close()
            raise RuntimeError(f"unsupported database schema version {version}")

    def __enter__(self) -> "Repository":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def close(self) -> None:
        self._db.close()

    @contextmanager
    def transaction(self) -> Iterator[None]:
        """Save everything inside the block, or nothing."""
        if self._db.in_transaction:
            yield
            return
        with self._db:
            self._db.execute("BEGIN")
            yield

    def add(self, record: Record) -> None:
        self._check_fictional_labels(record)
        table = TABLES[type(record)]
        row = record.model_dump(mode="json")
        for column in JSON_COLUMNS & row.keys():
            row[column] = json.dumps(row[column])
        # Table and column names come from this code, never from user input.
        columns = ", ".join(row)
        marks = ", ".join("?" for _ in row)
        with self.transaction():
            self._db.execute(
                f"INSERT INTO {table} ({columns}) VALUES ({marks})", list(row.values())
            )

    def get(self, model: type[R], record_id: str) -> R:
        found = self._select(model, "id", record_id)
        if not found:
            raise KeyError(f"no {model.__name__} with id {record_id!r}")
        return found[0]

    def claims_for_opportunity(self, opportunity_id: str) -> list[RevenueClaim]:
        return self._select(RevenueClaim, "opportunity_id", opportunity_id)

    def evidence_for_claim(self, claim_id: str) -> list[EvidenceRecord]:
        return self._select(EvidenceRecord, "claim_id", claim_id)

    def estimates_for_opportunity(self, opportunity_id: str) -> list[FinancialEstimate]:
        return self._select(FinancialEstimate, "opportunity_id", opportunity_id)

    def scores_for_claim(self, claim_id: str) -> list[ConfidenceScore]:
        """Oldest first."""
        return self._select(ConfidenceScore, "claim_id", claim_id)

    def delete_source(self, source_id: str) -> None:
        """Remove a source, what depends on it, and scores that relied on it."""
        with self.transaction():
            self._db.execute(
                "DELETE FROM confidence_scores WHERE claim_id IN "
                "(SELECT claim_id FROM evidence WHERE source_id = ?)",
                (source_id,),
            )
            self._db.execute("DELETE FROM sources WHERE id = ?", (source_id,))

    def purge_expired_sources(self, now: datetime) -> int:
        rows = self._db.execute("SELECT * FROM sources WHERE expires_at IS NOT NULL")
        expired = [
            source.id
            for source in (self._load(ResearchSource, row) for row in rows.fetchall())
            if source.expires_at is not None and source.expires_at <= now
        ]
        with self.transaction():
            for source_id in expired:
                self.delete_source(source_id)
        return len(expired)

    def _select(self, model: type[R], column: str, value: str) -> list[R]:
        rows = self._db.execute(
            f"SELECT * FROM {TABLES[model]} WHERE {column} = ? ORDER BY rowid", (value,)
        ).fetchall()
        return [self._load(model, row) for row in rows]

    def _load(self, model: type[R], row: sqlite3.Row) -> R:
        data = dict(row)
        for column in JSON_COLUMNS & data.keys():
            data[column] = json.loads(data[column])
        return model.model_validate(data)

    def _check_fictional_labels(self, record: Record) -> None:
        """Stop made-up and real research from being mixed."""
        if isinstance(record, RevenueClaim):
            parents = [("opportunities", record.opportunity_id), ("sources", record.source_id)]
        elif isinstance(record, EvidenceRecord):
            parents = [("claims", record.claim_id), ("sources", record.source_id)]
        else:
            return
        for table, parent_id in parents:
            row = self._db.execute(
                f"SELECT is_fictional FROM {table} WHERE id = ?", (parent_id,)
            ).fetchone()
            # A missing parent is rejected by the foreign key on insert.
            if row is not None and bool(row[0]) != record.is_fictional:
                raise ValueError("fictional and real records cannot be linked")
