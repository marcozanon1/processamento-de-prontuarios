"""Initial local schema. All dates are ISO 8601; event timestamps are UTC."""

SCHEMA_V1 = """
BEGIN IMMEDIATE;
CREATE TABLE settings (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    destination_root TEXT,
    retention_days INTEGER CHECK (retention_days > 0)
);
INSERT INTO settings(id) VALUES (1);

CREATE TABLE operators (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL CHECK (length(trim(name)) > 0)
);
CREATE TABLE batches (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    finished_at TEXT
);
CREATE TABLE attempts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    batch_id INTEGER NOT NULL REFERENCES batches,
    source TEXT NOT NULL,
    sha256 TEXT CHECK(length(sha256) = 64 AND sha256 NOT GLOB '*[^0-9a-f]*'),
    pages INTEGER CHECK(pages > 0),
    processed_on TEXT NOT NULL,
    scanned_on TEXT,
    used_processing_date INTEGER GENERATED ALWAYS AS (scanned_on IS NULL) STORED,
    layout TEXT,
    ocr_record TEXT, record_confidence REAL,
    ocr_registration TEXT, registration_confidence REAL,
    ocr_operator TEXT, operator_confidence REAL,
    operator_id INTEGER REFERENCES operators,
    medical_record TEXT, registration TEXT,
    patient_name TEXT, cpf TEXT, insurance_code TEXT, insurance_name TEXT,
    record_type TEXT CHECK(record_type IN ('interno', 'externo')),
    filing_date TEXT
);
CREATE INDEX attempts_batch ON attempts(batch_id);
CREATE INDEX attempts_date ON attempts(processed_on);
CREATE INDEX attempts_hash ON attempts(sha256);
CREATE INDEX attempts_pair ON attempts(medical_record, registration);

CREATE TABLE issues (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    attempt_id INTEGER NOT NULL REFERENCES attempts ON DELETE CASCADE,
    kind TEXT NOT NULL CHECK (kind IN ('review', 'error')),
    reason TEXT NOT NULL CHECK (length(trim(reason)) > 0),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    resolved_at TEXT
);
CREATE INDEX issues_attempt ON issues(attempt_id);

CREATE TABLE transfers (
    attempt_id INTEGER PRIMARY KEY REFERENCES attempts ON DELETE CASCADE,
    destination TEXT NOT NULL,
    started_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    verified_at TEXT,
    finished_at TEXT,
    outcome TEXT,
    CHECK (outcome IS NOT 'MOVED' OR verified_at IS NOT NULL)
);
CREATE TABLE completed (
    sha256 TEXT PRIMARY KEY NOT NULL,
    medical_record TEXT NOT NULL,
    registration TEXT NOT NULL
);
CREATE INDEX completed_pair ON completed(medical_record, registration);

CREATE VIEW history AS
SELECT a.*, coalesce(o.name, a.ocr_operator) AS operator_name,
       coalesce(a.scanned_on, a.processed_on) AS reporting_date,
       t.destination, t.started_at AS transfer_started_at,
       t.verified_at, t.finished_at AS transfer_finished_at, t.outcome
FROM attempts a
LEFT JOIN operators o ON a.operator_id = o.id
LEFT JOIN transfers t ON t.attempt_id = a.id;

PRAGMA user_version = 1;
COMMIT;
"""

MIGRATE_V2 = """
BEGIN IMMEDIATE;
ALTER TABLE operators ADD COLUMN active INTEGER NOT NULL DEFAULT 1
    CHECK (active IN (0, 1));
PRAGMA user_version = 2;
COMMIT;
"""

MIGRATE_V3 = """
BEGIN IMMEDIATE;
ALTER TABLE attempts ADD COLUMN encounter_id TEXT;
CREATE INDEX attempts_encounter ON attempts(encounter_id);
PRAGMA user_version = 3;
COMMIT;
"""

SCHEMA_V2 = SCHEMA_V1 + MIGRATE_V2
SCHEMA_V3 = SCHEMA_V2 + MIGRATE_V3

MIGRATE_V4 = """
BEGIN IMMEDIATE;
CREATE TABLE mixed_alerts (
    source TEXT PRIMARY KEY NOT NULL,
    sha256 TEXT NOT NULL,
    scanned_on TEXT,
    pages INTEGER NOT NULL,
    starts TEXT NOT NULL
);
CREATE TABLE split_parts (
    source TEXT NOT NULL,
    sha256 TEXT NOT NULL,
    scanned_on TEXT,
    PRIMARY KEY (source, sha256)
);
PRAGMA user_version = 4;
COMMIT;
"""

SCHEMA = SCHEMA_V3 + MIGRATE_V4
