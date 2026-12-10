-- Current diameter-sample and immutable revision evidence.
CREATE TABLE diameter_samples (
    code TEXT PRIMARY KEY NOT NULL
        CHECK (length(code) BETWEEN 1 AND 60),
    revision INTEGER NOT NULL DEFAULT 1
        CHECK (revision >= 1),
    withdrawn INTEGER NOT NULL DEFAULT 0
        CHECK (withdrawn IN (0, 1)),
    guide TEXT NOT NULL REFERENCES guide_slots(code) CHECK (length(guide) BETWEEN 1 AND 500),
    caliper TEXT NOT NULL REFERENCES calipers(code) CHECK (length(caliper) BETWEEN 1 AND 500),
    reading REAL NOT NULL CHECK (reading BETWEEN 0 AND 100),
    observed INTEGER NOT NULL CHECK (observed BETWEEN 0 AND 10000000),
    fixture TEXT NOT NULL CHECK (length(fixture) BETWEEN 1 AND 500),
    confidence REAL NOT NULL CHECK (confidence BETWEEN 0 AND 1),
    meter_seen INTEGER NOT NULL CHECK (meter_seen BETWEEN 1 AND 1000000)
);
CREATE INDEX diameter_samples_lookup
    ON diameter_samples (guide, withdrawn, code);
CREATE TABLE diameter_samples_revisions (
    code TEXT NOT NULL
        REFERENCES diameter_samples(code),
    revision INTEGER NOT NULL CHECK (revision >= 1),
    actor_role TEXT NOT NULL
        CHECK (actor_role IN ('admin','operator','viewer')),
    action TEXT NOT NULL
        CHECK (action IN ('registered', 'revised', 'withdrawn')),
    snapshot TEXT NOT NULL,
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (code, revision)
);
CREATE TRIGGER diameter_samples_revision_increments
BEFORE UPDATE ON diameter_samples
FOR EACH ROW
WHEN NEW.revision <> OLD.revision + 1 OR NEW.code <> OLD.code
BEGIN
    SELECT RAISE(ABORT, 'invalid revision step');
END;
CREATE TRIGGER diameter_samples_no_restore_on_update
BEFORE UPDATE ON diameter_samples
FOR EACH ROW
WHEN OLD.withdrawn = 1
BEGIN
    SELECT RAISE(ABORT, 'withdrawn references are read-only');
END;
