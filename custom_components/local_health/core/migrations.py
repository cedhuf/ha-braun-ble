"""The store's schema, one script per version: a store opens at its version and runs the rest."""

from __future__ import annotations

from . import series

MIGRATIONS = [
    """
    CREATE TABLE persons (
        id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        ha_person TEXT UNIQUE
    );
    CREATE TABLE measurements (
        id TEXT PRIMARY KEY,
        person_id TEXT REFERENCES persons(id),
        metric TEXT NOT NULL,
        value REAL NOT NULL,
        unit TEXT NOT NULL,
        measured_at INTEGER NOT NULL,
        received_at INTEGER NOT NULL,
        source TEXT NOT NULL,
        device_id TEXT,
        session_id TEXT,
        extra TEXT
    );
    CREATE INDEX measurements_by_person ON measurements(person_id, metric, measured_at);
    CREATE TABLE series (
        id INTEGER PRIMARY KEY,
        person_id TEXT REFERENCES persons(id),
        metric TEXT NOT NULL,
        source TEXT NOT NULL,
        unit TEXT NOT NULL,
        scale INTEGER NOT NULL,
        UNIQUE (person_id, metric, source)
    );
    CREATE TABLE blocks (
        series_id INTEGER NOT NULL REFERENCES series(id),
        hour INTEGER NOT NULL,
        data BLOB NOT NULL,
        PRIMARY KEY (series_id, hour)
    ) WITHOUT ROWID;
    CREATE TABLE rollups_minute (
        series_id INTEGER NOT NULL, bucket INTEGER NOT NULL,
        count INTEGER NOT NULL, mean REAL NOT NULL, min REAL NOT NULL, max REAL NOT NULL,
        PRIMARY KEY (series_id, bucket)
    ) WITHOUT ROWID;
    CREATE TABLE rollups_hour (
        series_id INTEGER NOT NULL, bucket INTEGER NOT NULL,
        count INTEGER NOT NULL, mean REAL NOT NULL, min REAL NOT NULL, max REAL NOT NULL,
        PRIMARY KEY (series_id, bucket)
    ) WITHOUT ROWID;
    CREATE TABLE changes (
        id INTEGER PRIMARY KEY,
        at INTEGER NOT NULL,
        operation TEXT NOT NULL,
        target TEXT NOT NULL,
        before TEXT,
        after TEXT
    );
    """,
    """
    CREATE TABLE links (
        entity_id TEXT PRIMARY KEY,
        config_entry_id TEXT NOT NULL,
        platform TEXT NOT NULL,
        metric TEXT NOT NULL,
        person_id TEXT NOT NULL REFERENCES persons(id),
        daily INTEGER NOT NULL,
        linked_at INTEGER NOT NULL
    );
    CREATE TABLE seen_entries (config_entry_id TEXT PRIMARY KEY);
    """,
    """
    CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
    INSERT INTO settings SELECT 'onboarded', '1' WHERE EXISTS (SELECT 1 FROM links);
    """,
    f"""
    DELETE FROM rollups_minute WHERE EXISTS (
        SELECT 1 FROM rollups_hour h WHERE h.series_id = rollups_minute.series_id
        AND h.bucket = rollups_minute.bucket - rollups_minute.bucket % {series.HOUR_MS}
        AND h.count <= {series.DENSE_HOUR}
    );
    CREATE TABLE rules (
        person_id TEXT NOT NULL,
        metric TEXT NOT NULL,
        origin_a TEXT NOT NULL,
        origin_b TEXT NOT NULL,
        preferred TEXT,
        created_at INTEGER NOT NULL,
        PRIMARY KEY (person_id, metric, origin_a, origin_b)
    );
    """,
    """
    CREATE TABLE sleep_stages (
        person_id TEXT NOT NULL,
        night TEXT NOT NULL,
        origin TEXT NOT NULL,
        start INTEGER NOT NULL,
        end INTEGER NOT NULL,
        stage TEXT NOT NULL
    );
    CREATE INDEX sleep_stages_night ON sleep_stages (person_id, night);
    """,
    # Apple imports now name the device behind each app: what came before cannot be split, so it
    # is set apart until the next import replaces it.
    """
    CREATE TABLE sources (
        origin TEXT PRIMARY KEY,
        family TEXT NOT NULL,
        kind TEXT NOT NULL,
        by_user INTEGER NOT NULL DEFAULT 0
    );
    UPDATE series SET source = 'apple_health_legacy/' || substr(source, 14)
        WHERE source LIKE 'apple_health/%';
    UPDATE sleep_stages SET origin = 'apple_health_legacy/' || substr(origin, 14)
        WHERE origin LIKE 'apple_health/%';
    """,
    # Copies are now found at write; the rules users set per pair of origins are gone.
    """
    DROP TABLE rules;
    """,
    # A day counter's total as the priority counts it, rebuilt from the samples.
    """
    CREATE TABLE day_totals (
        person_id TEXT NOT NULL,
        metric TEXT NOT NULL,
        day TEXT NOT NULL,
        start INTEGER NOT NULL,
        value REAL NOT NULL,
        origins TEXT NOT NULL,
        PRIMARY KEY (person_id, metric, day)
    ) WITHOUT ROWID;
    """,
    # A day counter's samples are amounts over intervals, or the running totals HA states hold.
    """
    ALTER TABLE series ADD COLUMN running_total INTEGER NOT NULL DEFAULT 0;
    UPDATE series SET running_total = 1 WHERE instr(source, '/') = 0;
    """,
    # What a body composition scale needs to know about each person.
    """
    ALTER TABLE persons ADD COLUMN height REAL;
    ALTER TABLE persons ADD COLUMN birth_date TEXT;
    ALTER TABLE persons ADD COLUMN sex TEXT;
    """,
]
