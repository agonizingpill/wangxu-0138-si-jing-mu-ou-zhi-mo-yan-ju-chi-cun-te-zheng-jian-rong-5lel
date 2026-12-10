-- Current feature-contract and immutable revision evidence.
CREATE TABLE feature_contracts (
    code TEXT PRIMARY KEY NOT NULL
        CHECK (length(code) BETWEEN 1 AND 60),
    revision INTEGER NOT NULL DEFAULT 1
        CHECK (revision >= 1),
    withdrawn INTEGER NOT NULL DEFAULT 0
        CHECK (withdrawn IN (0, 1)),
    epoch TEXT NOT NULL CHECK (epoch IN ('v1', 'v2', 'v3')),
    accepts_legacy INTEGER NOT NULL CHECK (accepts_legacy IN (0, 1)),
    max_age INTEGER NOT NULL CHECK (max_age BETWEEN 1 AND 10000),
    extra_error REAL NOT NULL CHECK (extra_error BETWEEN 0 AND 1),
    fallback TEXT NOT NULL CHECK (fallback IN ('manual_gauge', 'pause_demo')),
    owner TEXT NOT NULL CHECK (length(owner) BETWEEN 1 AND 500)
);
CREATE INDEX feature_contracts_lookup
    ON feature_contracts (epoch, withdrawn, code);
CREATE TABLE feature_contracts_revisions (
    code TEXT NOT NULL
        REFERENCES feature_contracts(code),
    revision INTEGER NOT NULL CHECK (revision >= 1),
    actor_role TEXT NOT NULL
        CHECK (actor_role IN ('admin','operator','viewer')),
    action TEXT NOT NULL
        CHECK (action IN ('registered', 'revised', 'withdrawn')),
    snapshot TEXT NOT NULL,
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (code, revision)
);
CREATE TRIGGER feature_contracts_revision_increments
BEFORE UPDATE ON feature_contracts
FOR EACH ROW
WHEN NEW.revision <> OLD.revision + 1 OR NEW.code <> OLD.code
BEGIN
    SELECT RAISE(ABORT, 'invalid revision step');
END;
CREATE TRIGGER feature_contracts_no_restore_on_update
BEFORE UPDATE ON feature_contracts
FOR EACH ROW
WHEN OLD.withdrawn = 1
BEGIN
    SELECT RAISE(ABORT, 'withdrawn references are read-only');
END;
