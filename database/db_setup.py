"""
database/db_setup.py — Schema Creation & Seed Data

Run this script ONCE to initialize the database tables and seed the
default tasks. Safe to re-run — uses IF NOT EXISTS and ON CONFLICT.

Usage:
    cd study-habit-tracker
    python -m database.db_setup

Tables created:
    1. tasks_list     — Master list of trackable tasks.
    2. daily_log      — Per-day, per-task completion status.
    3. streak_data    — Daily aggregate stats and streak counter.
    4. bot_sessions   — WhatsApp bot conversation state (per user).
"""

import logging
import sys
import io

# Fix Windows console encoding (cp1252 cannot print emoji/unicode)
if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
    sys.stdout = io.TextIOWrapper(
        sys.stdout.buffer, encoding="utf-8", errors="replace"
    )
    sys.stderr = io.TextIOWrapper(
        sys.stderr.buffer, encoding="utf-8", errors="replace"
    )

from database.connection import DatabaseManager, DatabaseError

logger = logging.getLogger("database.db_setup")

# ============================================================
# SQL: Table Definitions
# ============================================================

CREATE_TASKS_LIST = """
CREATE TABLE IF NOT EXISTS tasks_list (
    task_id     SERIAL PRIMARY KEY,
    task_name   VARCHAR(255) NOT NULL UNIQUE,
    category    VARCHAR(100) NOT NULL,
    is_active   BOOLEAN DEFAULT TRUE,
    created_at  TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

COMMENT ON TABLE tasks_list IS 'Master list of study/habit tasks to track daily.';
COMMENT ON COLUMN tasks_list.is_active IS 'Soft-delete flag. FALSE = hidden from daily tracking.';
"""

CREATE_DAILY_LOG = """
CREATE TABLE IF NOT EXISTS daily_log (
    log_id      SERIAL PRIMARY KEY,
    date        DATE NOT NULL,
    task_id     INTEGER NOT NULL REFERENCES tasks_list(task_id) ON DELETE CASCADE,
    status      BOOLEAN DEFAULT FALSE,
    updated_at  TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    CONSTRAINT uq_daily_log_date_task UNIQUE (date, task_id)
);

CREATE INDEX IF NOT EXISTS idx_daily_log_date ON daily_log (date);
CREATE INDEX IF NOT EXISTS idx_daily_log_task ON daily_log (task_id);

COMMENT ON TABLE daily_log IS 'One row per task per day. status=TRUE means completed.';
"""

CREATE_STREAK_DATA = """
CREATE TABLE IF NOT EXISTS streak_data (
    date                  DATE PRIMARY KEY,
    total_tasks_completed INTEGER DEFAULT 0,
    total_tasks           INTEGER DEFAULT 0,
    completion_rate       REAL DEFAULT 0.0,
    streak_count          INTEGER DEFAULT 0,
    updated_at            TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

COMMENT ON TABLE streak_data IS 'Daily aggregates. streak_count increments when completion_rate >= 0.80.';
"""

CREATE_BOT_SESSIONS = """
CREATE TABLE IF NOT EXISTS bot_sessions (
    phone_number      VARCHAR(30) PRIMARY KEY,
    current_state     VARCHAR(50) DEFAULT 'IDLE',
    current_task_index INTEGER DEFAULT 0,
    session_date      DATE,
    updated_at        TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

COMMENT ON TABLE bot_sessions IS 'Tracks WhatsApp bot conversation state per user.';
"""

# ============================================================
# SQL: Seed Data
# ============================================================

SEED_TASKS = """
INSERT INTO tasks_list (task_name, category)
VALUES
    ('Nicos Weg',        'German'),
    ('Shehata Deutsch',  'German'),
    ('Busuu/Anki',       'German'),
    ('Python Course',    'Data Science'),
    ('Python Practice',  'Data Science'),
    ('SQL',              'Data Science')
ON CONFLICT (task_name) DO NOTHING;
"""

# ============================================================
# Setup Functions
# ============================================================

# Ordered list — tables must be created in dependency order.
_TABLE_STATEMENTS = [
    ("tasks_list",   CREATE_TASKS_LIST),
    ("daily_log",    CREATE_DAILY_LOG),
    ("streak_data",  CREATE_STREAK_DATA),
    ("bot_sessions", CREATE_BOT_SESSIONS),
]


def create_tables(db: DatabaseManager) -> None:
    """
    Create all required tables (idempotent — safe to re-run).

    Args:
        db: Active DatabaseManager instance.
    """
    with db.transaction() as cur:
        for table_name, ddl in _TABLE_STATEMENTS:
            logger.info("Creating table: %s", table_name)
            cur.execute(ddl)
            logger.info("  ✓ %s ready.", table_name)

    logger.info("All tables created successfully.")


def seed_default_tasks(db: DatabaseManager) -> None:
    """
    Insert the default study tasks (idempotent — skips duplicates).

    Args:
        db: Active DatabaseManager instance.
    """
    with db.transaction() as cur:
        cur.execute(SEED_TASKS)
        logger.info("Default tasks seeded (duplicates skipped).")


def verify_setup(db: DatabaseManager) -> None:
    """
    Print a summary of the database contents to confirm setup.

    Args:
        db: Active DatabaseManager instance.
    """
    with db.cursor(dict_cursor=True) as cur:
        # Count tasks
        cur.execute("SELECT COUNT(*) AS cnt FROM tasks_list")
        task_count = cur.fetchone()["cnt"]

        # List tasks
        cur.execute(
            "SELECT task_id, task_name, category, is_active "
            "FROM tasks_list ORDER BY task_id"
        )
        tasks = cur.fetchall()

    print("\n" + "=" * 55)
    print("  DATABASE VERIFICATION")
    print("=" * 55)
    print(f"  Total tasks in tasks_list: {task_count}")
    print("-" * 55)
    print(f"  {'ID':<4} {'Task Name':<20} {'Category':<15} {'Active'}")
    print("-" * 55)
    for t in tasks:
        active_icon = "[YES]" if t["is_active"] else "[NO] "
        print(
            f"  {t['task_id']:<4} {t['task_name']:<20} "
            f"{t['category']:<15} {active_icon}"
        )
    print("=" * 55 + "\n")


# ============================================================
# Main Entry Point
# ============================================================

def main() -> None:
    """Run the full database setup: connect → create tables → seed → verify."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s  %(levelname)-8s  %(name)s  %(message)s",
        datefmt="%H:%M:%S",
    )

    print("\n[*] Study & Habit Tracker -- Database Setup\n")

    # Step 1: Connect
    print("Step 1/4: Connecting to database...")
    try:
        db = DatabaseManager()
    except DatabaseError as exc:
        print(f"\n[FATAL] {exc}")
        print("   -> Make sure your .env file has the correct DB credentials.")
        sys.exit(1)

    if not db.test_connection():
        print("[FAIL] Connection test failed. Aborting.")
        sys.exit(1)
    print("  [OK] Connected successfully.\n")

    # Step 2: Create tables
    print("Step 2/4: Creating tables...")
    try:
        create_tables(db)
    except DatabaseError as exc:
        print(f"\n[FAIL] Failed to create tables: {exc}")
        sys.exit(1)
    print("  [OK] All tables ready.\n")

    # Step 3: Seed data
    print("Step 3/4: Seeding default tasks...")
    try:
        seed_default_tasks(db)
    except DatabaseError as exc:
        print(f"\n[FAIL] Failed to seed data: {exc}")
        sys.exit(1)
    print("  [OK] Seed data inserted.\n")

    # Step 4: Verify
    print("Step 4/4: Verifying setup...")
    try:
        verify_setup(db)
    except DatabaseError as exc:
        print(f"\n[WARN] Verification query failed: {exc}")
        print("   Tables were created, but verification could not read them.")
        sys.exit(1)

    print("[DONE] Database setup complete! You're ready to go.\n")


if __name__ == "__main__":
    main()
