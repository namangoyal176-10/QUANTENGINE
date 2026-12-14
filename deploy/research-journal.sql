-- Run as the research database/schema owner. Create separate LOGIN roles before applying grants.
CREATE SCHEMA IF NOT EXISTS research_shadow;
SET search_path TO research_shadow, pg_catalog;

CREATE TABLE IF NOT EXISTS batches (
    target text PRIMARY KEY, source text NOT NULL CHECK (source < target),
    issued_at text NOT NULL, cutoff text NOT NULL, model text NOT NULL,
    threshold double precision NOT NULL CHECK (threshold BETWEEN 0 AND 1),
    recorded_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    issuing_transaction bigint NOT NULL DEFAULT txid_current(),
    imported boolean NOT NULL DEFAULT false,
    CHECK (issued_at::timestamptz < cutoff::timestamptz)
);
CREATE TABLE IF NOT EXISTS forecasts (
    target text REFERENCES batches(target), symbol text, previous_close double precision NOT NULL CHECK (previous_close > 0),
    volume bigint NOT NULL CHECK (volume >= 0), predicted smallint NOT NULL CHECK (predicted BETWEEN 0 AND 2),
    confidence double precision NOT NULL CHECK (confidence BETWEEN 0 AND 1),
    baseline smallint NOT NULL CHECK (baseline BETWEEN 0 AND 2),
    accepted smallint NOT NULL CHECK (accepted IN (0,1)),
    paper_buy smallint NOT NULL CHECK (paper_buy IN (0,1)),
    CHECK (paper_buy = 0 OR (accepted = 1 AND predicted = 2)),
    PRIMARY KEY(target,symbol)
);
CREATE TABLE IF NOT EXISTS outcomes (
    target text, symbol text, observed smallint NOT NULL CHECK (observed BETWEEN 0 AND 2),
    net_paper double precision NOT NULL, filled smallint NOT NULL CHECK (filled IN (0,1)),
    resolved_at text NOT NULL, PRIMARY KEY(target,symbol),
    FOREIGN KEY(target,symbol) REFERENCES forecasts(target,symbol)
);
CREATE TABLE IF NOT EXISTS maturities(target text PRIMARY KEY, verified_at text NOT NULL);
CREATE TABLE IF NOT EXISTS challengers(month text PRIMARY KEY, metadata jsonb NOT NULL);
CREATE TABLE IF NOT EXISTS runs(
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    recorded_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    state text NOT NULL CHECK (state IN ('ok','failed')),
    summary jsonb NOT NULL
);

CREATE OR REPLACE FUNCTION deny_mutation() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'Research journal records are append-only';
END
$$;
CREATE OR REPLACE FUNCTION enforce_issue() RETURNS trigger LANGUAGE plpgsql
SET search_path = research_shadow, pg_catalog AS $$
DECLARE batch batches%ROWTYPE;
BEGIN
    IF TG_TABLE_NAME = 'batches' THEN
        IF NEW.imported THEN
            IF NOT pg_has_role(current_user, (SELECT relowner FROM pg_class WHERE oid = TG_RELID), 'USAGE') THEN
                RAISE EXCEPTION 'Only the schema owner can import original local records';
            END IF;
        ELSIF clock_timestamp() >= NEW.cutoff::timestamptz OR NEW.issued_at::timestamptz > clock_timestamp() THEN
            RAISE EXCEPTION 'Forecast must be recorded before the opening cutoff';
        END IF;
    ELSE
        SELECT * INTO STRICT batch FROM batches WHERE target = NEW.target;
        IF batch.issuing_transaction != txid_current() OR (NOT batch.imported AND clock_timestamp() >= batch.cutoff::timestamptz) THEN
            RAISE EXCEPTION 'Forecast rows must be recorded in their original issue transaction before cutoff';
        END IF;
    END IF;
    RETURN NEW;
END
$$;

DO $$
DECLARE journal_table text;
BEGIN
    FOREACH journal_table IN ARRAY ARRAY['batches','forecasts','outcomes','maturities','challengers','runs'] LOOP
        EXECUTE format('DROP TRIGGER IF EXISTS immutable ON %I', journal_table);
        EXECUTE format('CREATE TRIGGER immutable BEFORE UPDATE OR DELETE OR TRUNCATE ON %I FOR EACH STATEMENT EXECUTE FUNCTION deny_mutation()', journal_table);
    END LOOP;
END
$$;
DROP TRIGGER IF EXISTS check_issue ON batches;
CREATE TRIGGER check_issue BEFORE INSERT ON batches FOR EACH ROW EXECUTE FUNCTION enforce_issue();
DROP TRIGGER IF EXISTS check_issue ON forecasts;
CREATE TRIGGER check_issue BEFORE INSERT ON forecasts FOR EACH ROW EXECUTE FUNCTION enforce_issue();

REVOKE ALL ON SCHEMA research_shadow FROM PUBLIC;
REVOKE ALL ON ALL TABLES IN SCHEMA research_shadow FROM PUBLIC;
RESET search_path;
