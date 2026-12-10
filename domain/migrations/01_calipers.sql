-- Current caliper and immutable revision evidence.
CREATE TABLE calipers (
    code TEXT PRIMARY KEY NOT NULL
        CHECK (length(code) BETWEEN 1 AND 60),
    revision INTEGER NOT NULL DEFAULT 1
        CHECK (revision >= 1),
    withdrawn INTEGER NOT NULL DEFAULT 0
        CHECK (withdrawn IN (0, 1)),
    unit TEXT NOT NULL CHECK (unit IN ('mm', 'cm', 'inch')),
    offset_mm REAL NOT NULL CHECK (offset_mm BETWEEN -1 AND 1),
    uncertainty_mm REAL NOT NULL CHECK (uncertainty_mm BETWEEN 0.001 AND 1),
    expires_at INTEGER NOT NULL CHECK (expires_at BETWEEN 1 AND 10000000),
    firmware TEXT NOT NULL CHECK (firmware IN ('v1', 'v2', 'v3')),
    standard TEXT NOT NULL CHECK (length(standard) BETWEEN 1 AND 500)
);
CREATE INDEX calipers_lookup
    ON calipers (unit, withdrawn, code);
CREATE TABLE calipers_revisions (
    code TEXT NOT NULL
        REFERENCES calipers(code),
    revision INTEGER NOT NULL CHECK (revision >= 1),
    actor_role TEXT NOT NULL
        CHECK (actor_role IN ('admin','operator','viewer')),
    action TEXT NOT NULL
        CHECK (action IN ('registered', 'revised', 'withdrawn')),
    snapshot TEXT NOT NULL,
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (code, revision)
);
CREATE TRIGGER calipers_revision_increments
BEFORE UPDATE ON calipers
FOR EACH ROW
WHEN NEW.revision <> OLD.revision + 1 OR NEW.code <> OLD.code
BEGIN
    SELECT RAISE(ABORT, 'invalid revision step');
END;
CREATE TRIGGER calipers_no_restore_on_update
BEFORE UPDATE ON calipers
FOR EACH ROW
WHEN OLD.withdrawn = 1
BEGIN
    SELECT RAISE(ABORT, 'withdrawn references are read-only');
END;
