-- Schema version 1, the baseline. Later versions are in migrations/. Money is stored as TEXT to keep exact decimal values.
BEGIN;

CREATE TABLE opportunities (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    description TEXT NOT NULL,
    category TEXT NOT NULL,
    status TEXT NOT NULL,
    is_fictional INTEGER NOT NULL CHECK (is_fictional IN (0, 1)),
    created_at TEXT NOT NULL
) STRICT;

CREATE TABLE sources (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    source_type TEXT NOT NULL,
    platform TEXT NOT NULL,
    origin_key TEXT NOT NULL,
    url TEXT,
    author TEXT,
    published_at TEXT,
    retrieved_at TEXT NOT NULL,
    expires_at TEXT,
    incentives TEXT NOT NULL,
    is_fictional INTEGER NOT NULL CHECK (is_fictional IN (0, 1))
) STRICT;

CREATE TABLE claims (
    id TEXT PRIMARY KEY,
    opportunity_id TEXT NOT NULL REFERENCES opportunities(id) ON DELETE CASCADE,
    source_id TEXT NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
    text TEXT NOT NULL,
    claimant TEXT NOT NULL,
    reporter TEXT NOT NULL,
    amount TEXT NOT NULL,
    currency TEXT NOT NULL,
    basis TEXT NOT NULL,
    period TEXT NOT NULL,
    costs_disclosed INTEGER NOT NULL,
    hours_disclosed INTEGER NOT NULL,
    method_disclosed INTEGER NOT NULL,
    presented_as_typical INTEGER NOT NULL,
    guarantees_results INTEGER NOT NULL,
    uses_urgency INTEGER NOT NULL,
    requires_payment INTEGER NOT NULL,
    is_fictional INTEGER NOT NULL CHECK (is_fictional IN (0, 1))
) STRICT;

CREATE TABLE evidence (
    id TEXT PRIMARY KEY,
    claim_id TEXT NOT NULL REFERENCES claims(id) ON DELETE CASCADE,
    source_id TEXT NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
    stance TEXT NOT NULL,
    method TEXT NOT NULL,
    relationship TEXT NOT NULL,
    summary TEXT NOT NULL,
    confirmed_amount TEXT,
    confirmed_currency TEXT,
    confirmed_basis TEXT,
    confirmed_period TEXT,
    added_at TEXT NOT NULL,
    is_fictional INTEGER NOT NULL CHECK (is_fictional IN (0, 1))
) STRICT;

CREATE TABLE financial_estimates (
    id TEXT PRIMARY KEY,
    opportunity_id TEXT NOT NULL REFERENCES opportunities(id) ON DELETE CASCADE,
    scenario TEXT NOT NULL,
    currency TEXT NOT NULL,
    unit_price TEXT NOT NULL,
    units_per_month TEXT NOT NULL,
    variable_cost_per_unit TEXT NOT NULL,
    platform_fee_rate TEXT NOT NULL,
    refund_rate TEXT NOT NULL,
    fixed_monthly_costs TEXT NOT NULL,
    startup_costs TEXT NOT NULL,
    tax_rate TEXT NOT NULL,
    ramp_months INTEGER NOT NULL,
    horizon_months INTEGER NOT NULL,
    assumptions TEXT NOT NULL,
    created_at TEXT NOT NULL
) STRICT;

CREATE TABLE confidence_scores (
    id TEXT PRIMARY KEY,
    claim_id TEXT NOT NULL REFERENCES claims(id) ON DELETE CASCADE,
    rubric_version TEXT NOT NULL,
    classification TEXT NOT NULL,
    disputed INTEGER NOT NULL CHECK (disputed IN (0, 1)),
    score INTEGER NOT NULL CHECK (score BETWEEN 0 AND 100),
    components TEXT NOT NULL,
    red_flags TEXT NOT NULL,
    reasons TEXT NOT NULL,
    scored_at TEXT NOT NULL
) STRICT;

CREATE INDEX idx_claims_opportunity ON claims(opportunity_id);
CREATE INDEX idx_claims_source ON claims(source_id);
CREATE INDEX idx_evidence_claim ON evidence(claim_id);
CREATE INDEX idx_evidence_source ON evidence(source_id);
CREATE INDEX idx_estimates_opportunity ON financial_estimates(opportunity_id);
CREATE INDEX idx_scores_claim ON confidence_scores(claim_id);

-- History is kept: scores and estimates are added, never edited.
CREATE TRIGGER scores_are_append_only BEFORE UPDATE ON confidence_scores
BEGIN SELECT RAISE(ABORT, 'confidence scores are append-only'); END;

CREATE TRIGGER estimates_are_append_only BEFORE UPDATE ON financial_estimates
BEGIN SELECT RAISE(ABORT, 'financial estimates are append-only'); END;

PRAGMA user_version = 1;
COMMIT;
