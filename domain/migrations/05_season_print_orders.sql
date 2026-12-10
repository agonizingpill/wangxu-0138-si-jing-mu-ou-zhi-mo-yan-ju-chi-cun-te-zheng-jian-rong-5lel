-- 季印线径底图：一季一张付印单。首次交场单即冻结选版结果与逐场尺版快照，
-- 断线重试、事后修订尺记录都不得改变凭季号查到的版别与副图场数/分钟。
CREATE TABLE season_print_orders (
    season TEXT PRIMARY KEY NOT NULL
        CHECK (length(season) BETWEEN 1 AND 80),
    request_digest TEXT NOT NULL CHECK (length(request_digest) = 64),
    request_key TEXT CHECK (request_key IS NULL OR length(request_key) BETWEEN 1 AND 96),
    policy TEXT NOT NULL
        CHECK (policy IN ('fewest_hangs', 'least_blocking', 'caller_choice')),
    base_version TEXT NOT NULL CHECK (base_version IN ('old', 'new')),
    base_firmware TEXT NOT NULL CHECK (base_firmware IN ('v1', 'v2')),
    supplement_version TEXT NOT NULL CHECK (supplement_version IN ('old', 'new')),
    total_shows INTEGER NOT NULL CHECK (total_shows >= 0),
    total_minutes INTEGER NOT NULL CHECK (total_minutes >= 0),
    old_shows INTEGER NOT NULL CHECK (old_shows >= 0),
    old_minutes INTEGER NOT NULL CHECK (old_minutes >= 0),
    new_shows INTEGER NOT NULL CHECK (new_shows >= 0),
    new_minutes INTEGER NOT NULL CHECK (new_minutes >= 0),
    supplement_shows INTEGER NOT NULL CHECK (supplement_shows >= 0),
    supplement_minutes INTEGER NOT NULL CHECK (supplement_minutes >= 0),
    result_json TEXT NOT NULL,
    actor_role TEXT NOT NULL
        CHECK (actor_role IN ('admin', 'operator', 'viewer')),
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- 每场一行的冻结证据：导孔、开演时刻、占台分钟与开演时所用尺版。
CREATE TABLE season_print_lines (
    id INTEGER PRIMARY KEY,
    season TEXT NOT NULL
        REFERENCES season_print_orders(season) ON DELETE CASCADE,
    line_no INTEGER NOT NULL CHECK (line_no >= 1),
    guide TEXT NOT NULL CHECK (length(guide) BETWEEN 1 AND 120),
    start_at INTEGER NOT NULL CHECK (start_at BETWEEN 0 AND 100000000),
    minutes INTEGER NOT NULL CHECK (minutes BETWEEN 1 AND 100000),
    ruler_version TEXT NOT NULL CHECK (ruler_version IN ('old', 'new')),
    ruler_firmware TEXT NOT NULL CHECK (ruler_firmware IN ('v1', 'v2')),
    ruler_label TEXT NOT NULL CHECK (length(ruler_label) BETWEEN 1 AND 120),
    ruler_ref TEXT,
    UNIQUE (season, line_no)
);
CREATE INDEX season_print_lines_season_version
    ON season_print_lines (season, ruler_version, line_no);

-- 付印单的不可变修订证据（首次付印写入一条 printed 快照）。
CREATE TABLE season_print_revisions (
    season TEXT NOT NULL
        REFERENCES season_print_orders(season),
    revision INTEGER NOT NULL CHECK (revision >= 1),
    actor_role TEXT NOT NULL
        CHECK (actor_role IN ('admin', 'operator', 'viewer')),
    action TEXT NOT NULL CHECK (action IN ('printed')),
    snapshot TEXT NOT NULL,
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (season, revision)
);
