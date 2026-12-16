import sqlite3
from pathlib import Path


SCHEMA_SQL = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS pack_versions (
    id INTEGER PRIMARY KEY,
    schema_version INTEGER NOT NULL CHECK (schema_version = 1),
    pack_id TEXT NOT NULL,
    version INTEGER NOT NULL CHECK (version > 0),
    profile_id TEXT NOT NULL,
    digest TEXT NOT NULL,
    UNIQUE (profile_id, pack_id, version),
    UNIQUE (id, profile_id),
    CHECK (trim(pack_id) <> ''),
    CHECK (trim(profile_id) <> ''),
    CHECK (trim(digest) <> '')
);

CREATE TABLE IF NOT EXISTS active_packs (
    profile_id TEXT PRIMARY KEY,
    pack_version_id INTEGER NOT NULL,
    FOREIGN KEY (pack_version_id, profile_id)
        REFERENCES pack_versions(id, profile_id)
        ON DELETE RESTRICT
);

CREATE TABLE IF NOT EXISTS sources (
    pack_version_id INTEGER NOT NULL,
    source_id TEXT NOT NULL,
    revision_id TEXT NOT NULL,
    authority TEXT NOT NULL,
    title TEXT NOT NULL,
    edition TEXT NOT NULL,
    setting TEXT NOT NULL,
    approval TEXT NOT NULL,
    permitted_use TEXT NOT NULL,
    payer_scope TEXT NOT NULL,
    payer_id TEXT,
    effective_from TEXT NOT NULL,
    effective_to TEXT,
    source_url TEXT,
    PRIMARY KEY (pack_version_id, revision_id),
    CHECK (trim(source_id) <> ''),
    CHECK (trim(revision_id) <> ''),
    CHECK (trim(authority) <> ''),
    CHECK (trim(title) <> ''),
    CHECK (trim(edition) <> ''),
    FOREIGN KEY (pack_version_id)
        REFERENCES pack_versions(id)
        ON DELETE CASCADE,
    CHECK (setting = 'PROFESSIONAL'),
    CHECK (approval IN ('APPROVED', 'DRAFT')),
    CHECK (permitted_use = 'SYNTHETIC_DEMO_ONLY'),
    CHECK (payer_scope IN ('PROFILE_WIDE', 'PAYER')),
    CHECK (
        (payer_scope = 'PAYER' AND payer_id IS NOT NULL AND payer_id <> '')
        OR
        (payer_scope = 'PROFILE_WIDE' AND (payer_id IS NULL OR payer_id = ''))
    ),
    CHECK (
        effective_to IS NULL OR effective_from < effective_to
    )
);

CREATE TABLE IF NOT EXISTS passages (
    pack_version_id INTEGER NOT NULL,
    passage_id TEXT NOT NULL,
    revision_id TEXT NOT NULL,
    rule_key TEXT NOT NULL,
    locator TEXT NOT NULL,
    text TEXT NOT NULL,
    PRIMARY KEY (pack_version_id, passage_id),
    CHECK (trim(passage_id) <> ''),
    CHECK (trim(revision_id) <> ''),
    CHECK (trim(rule_key) <> ''),
    CHECK (trim(locator) <> ''),
    CHECK (trim(text) <> ''),
    FOREIGN KEY (pack_version_id)
        REFERENCES pack_versions(id)
        ON DELETE CASCADE,
    FOREIGN KEY (pack_version_id, revision_id)
        REFERENCES sources(pack_version_id, revision_id)
        ON DELETE RESTRICT
);

CREATE TABLE IF NOT EXISTS answer_points (
    pack_version_id INTEGER NOT NULL,
    answer_id TEXT NOT NULL,
    passage_id TEXT NOT NULL,
    text TEXT NOT NULL,
    PRIMARY KEY (pack_version_id, answer_id),
    CHECK (trim(answer_id) <> ''),
    CHECK (trim(passage_id) <> ''),
    CHECK (trim(text) <> ''),
    FOREIGN KEY (pack_version_id)
        REFERENCES pack_versions(id)
        ON DELETE CASCADE,
    FOREIGN KEY (pack_version_id, passage_id)
        REFERENCES passages(pack_version_id, passage_id)
        ON DELETE RESTRICT
);

CREATE TABLE IF NOT EXISTS codes (
    pack_version_id INTEGER NOT NULL,
    code_system TEXT NOT NULL,
    code_set_version TEXT NOT NULL,
    code TEXT NOT NULL,
    label TEXT NOT NULL,
    passage_id TEXT NOT NULL,
    PRIMARY KEY (
        pack_version_id,
        code_system,
        code_set_version,
        code,
        passage_id
    ),
    CHECK (trim(code_system) <> ''),
    CHECK (trim(code_set_version) <> ''),
    CHECK (trim(code) <> ''),
    CHECK (trim(label) <> ''),
    CHECK (trim(passage_id) <> ''),
    FOREIGN KEY (pack_version_id)
        REFERENCES pack_versions(id)
        ON DELETE CASCADE,
    FOREIGN KEY (pack_version_id, passage_id)
        REFERENCES passages(pack_version_id, passage_id)
        ON DELETE RESTRICT
);

CREATE INDEX IF NOT EXISTS idx_sources_profile_dates
    ON sources(payer_scope, payer_id, effective_from, effective_to);
CREATE INDEX IF NOT EXISTS idx_passages_rule
    ON passages(pack_version_id, rule_key);
CREATE INDEX IF NOT EXISTS idx_codes_lookup
    ON codes(pack_version_id, code_system, code_set_version, code);
"""


def connect(db_path: str | Path) -> sqlite3.Connection:
    connection = sqlite3.connect(str(db_path))
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def initialize_database(db_path: str | Path) -> sqlite3.Connection:
    connection = connect(db_path)
    try:
        connection.executescript(SCHEMA_SQL)
        connection.commit()
        return connection
    except Exception:
        connection.close()
        raise


def init_db(db_path: str | Path) -> sqlite3.Connection:
    return initialize_database(db_path)


def init_database(db_path: str | Path) -> sqlite3.Connection:
    return initialize_database(db_path)
