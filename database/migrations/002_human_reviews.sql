-- Schema version 2: a person's own judgment of a claim, used to calibrate the rubric.
BEGIN;

CREATE TABLE human_reviews (
    id TEXT PRIMARY KEY,
    claim_id TEXT NOT NULL REFERENCES claims(id) ON DELETE CASCADE,
    reviewer TEXT NOT NULL,
    expected_classification TEXT NOT NULL,
    expected_disputed INTEGER NOT NULL CHECK (expected_disputed IN (0, 1)),
    expected_score INTEGER NOT NULL CHECK (expected_score BETWEEN 0 AND 100),
    notes TEXT,
    reviewed_at TEXT NOT NULL
) STRICT;

CREATE INDEX idx_reviews_claim ON human_reviews(claim_id);

CREATE TRIGGER reviews_are_append_only BEFORE UPDATE ON human_reviews
BEGIN SELECT RAISE(ABORT, 'human reviews are append-only'); END;

PRAGMA user_version = 2;
COMMIT;
