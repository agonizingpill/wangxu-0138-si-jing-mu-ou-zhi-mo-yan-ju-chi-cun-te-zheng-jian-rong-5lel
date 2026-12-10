-- Current puppet-check and immutable revision evidence.
CREATE TABLE puppet_checks (
    code TEXT PRIMARY KEY NOT NULL
        CHECK (length(code) BETWEEN 1 AND 60),
    revision INTEGER NOT NULL DEFAULT 1
        CHECK (revision >= 1),
    withdrawn INTEGER NOT NULL DEFAULT 0
        CHECK (withdrawn IN (0, 1)),
    guide TEXT NOT NULL REFERENCES guide_slots(code) CHECK (length(guide) BETWEEN 1 AND 500),
    contract TEXT NOT NULL REFERENCES feature_contracts(code) CHECK (length(contract) BETWEEN 1 AND 500),
    expected_fixture TEXT NOT NULL CHECK (length(expected_fixture) BETWEEN 1 AND 500),
    verified_guide INTEGER NOT NULL CHECK (verified_guide BETWEEN 1 AND 1000000),
    minimum_mm REAL NOT NULL CHECK (minimum_mm BETWEEN 0.1 AND 20),
    witness TEXT NOT NULL CHECK (length(witness) BETWEEN 1 AND 500)
);
CREATE INDEX puppet_checks_lookup
    ON puppet_checks (guide, withdrawn, code);
CREATE TABLE puppet_checks_revisions (
    code TEXT NOT NULL
        REFERENCES puppet_checks(code),
    revision INTEGER NOT NULL CHECK (revision >= 1),
    actor_role TEXT NOT NULL
        CHECK (actor_role IN ('admin','operator','viewer')),
    action TEXT NOT NULL
        CHECK (action IN ('registered', 'revised', 'withdrawn')),
    snapshot TEXT NOT NULL,
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (code, revision)
);
CREATE TRIGGER puppet_checks_revision_increments
BEFORE UPDATE ON puppet_checks
FOR EACH ROW
WHEN NEW.revision <> OLD.revision + 1 OR NEW.code <> OLD.code
BEGIN
    SELECT RAISE(ABORT, 'invalid revision step');
END;
CREATE TRIGGER puppet_checks_no_restore_on_update
BEFORE UPDATE ON puppet_checks
FOR EACH ROW
WHEN OLD.withdrawn = 1
BEGIN
    SELECT RAISE(ABORT, 'withdrawn references are read-only');
END;
