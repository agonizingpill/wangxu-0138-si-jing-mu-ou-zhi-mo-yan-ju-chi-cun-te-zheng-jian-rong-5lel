-- Current guide-slot and immutable revision evidence.
CREATE TABLE guide_slots (
    code TEXT PRIMARY KEY NOT NULL
        CHECK (length(code) BETWEEN 1 AND 60),
    revision INTEGER NOT NULL DEFAULT 1
        CHECK (revision >= 1),
    withdrawn INTEGER NOT NULL DEFAULT 0
        CHECK (withdrawn IN (0, 1)),
    puppet TEXT NOT NULL CHECK (length(puppet) BETWEEN 1 AND 500),
    opening_mm REAL NOT NULL CHECK (opening_mm BETWEEN 0.1 AND 20),
    depth_mm REAL NOT NULL CHECK (depth_mm BETWEEN 0.1 AND 30),
    margin_mm REAL NOT NULL CHECK (margin_mm BETWEEN 0.01 AND 2),
    assembly TEXT NOT NULL CHECK (assembly IN ('paper-model', 'felt-model')),
    reference TEXT NOT NULL CHECK (length(reference) BETWEEN 1 AND 500)
);
CREATE INDEX guide_slots_lookup
    ON guide_slots (puppet, withdrawn, code);
CREATE TABLE guide_slots_revisions (
    code TEXT NOT NULL
        REFERENCES guide_slots(code),
    revision INTEGER NOT NULL CHECK (revision >= 1),
    actor_role TEXT NOT NULL
        CHECK (actor_role IN ('admin','operator','viewer')),
    action TEXT NOT NULL
        CHECK (action IN ('registered', 'revised', 'withdrawn')),
    snapshot TEXT NOT NULL,
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (code, revision)
);
CREATE TRIGGER guide_slots_revision_increments
BEFORE UPDATE ON guide_slots
FOR EACH ROW
WHEN NEW.revision <> OLD.revision + 1 OR NEW.code <> OLD.code
BEGIN
    SELECT RAISE(ABORT, 'invalid revision step');
END;
CREATE TRIGGER guide_slots_no_restore_on_update
BEFORE UPDATE ON guide_slots
FOR EACH ROW
WHEN OLD.withdrawn = 1
BEGIN
    SELECT RAISE(ABORT, 'withdrawn references are read-only');
END;
