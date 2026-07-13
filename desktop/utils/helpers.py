"""
desktop/utils/helpers.py — Shared Utility Functions

Provides date formatting, streak calculation, and completion rate
logic used by both the Desktop GUI and the WhatsApp Bot.
"""

import logging
from datetime import date, timedelta
from typing import Optional

from database.connection import DatabaseManager, DatabaseError

logger = logging.getLogger("desktop.utils.helpers")

# The minimum daily completion rate required to maintain a streak.
STREAK_THRESHOLD = 0.80  # 80%


# ============================================================
# Date Helpers
# ============================================================

def format_date(d: date) -> str:
    """Format a date as 'Mon, 14 Jul 2025'."""
    return d.strftime("%a, %d %b %Y")


def format_date_short(d: date) -> str:
    """Format a date as '14/07/2025'."""
    return d.strftime("%d/%m/%Y")


def format_date_iso(d: date) -> str:
    """Format a date as '2025-07-14' (ISO 8601)."""
    return d.isoformat()


# ============================================================
# Task Queries
# ============================================================

def get_active_tasks(db: DatabaseManager) -> list[dict]:
    """
    Fetch all active tasks from the database.

    Returns:
        List of dicts with keys: task_id, task_name, category, is_active.
    """
    with db.cursor(dict_cursor=True) as cur:
        cur.execute(
            "SELECT task_id, task_name, category, is_active "
            "FROM tasks_list "
            "WHERE is_active = TRUE "
            "ORDER BY category, task_id"
        )
        return cur.fetchall()


def get_all_tasks(db: DatabaseManager) -> list[dict]:
    """
    Fetch ALL tasks (including inactive) from the database.

    Returns:
        List of dicts with keys: task_id, task_name, category, is_active.
    """
    with db.cursor(dict_cursor=True) as cur:
        cur.execute(
            "SELECT task_id, task_name, category, is_active "
            "FROM tasks_list "
            "ORDER BY category, task_id"
        )
        return cur.fetchall()


def get_all_categories(db: DatabaseManager) -> list[str]:
    """
    Fetch distinct category names from the database.

    Returns:
        Sorted list of unique category strings.
    """
    with db.cursor(dict_cursor=True) as cur:
        cur.execute(
            "SELECT DISTINCT category FROM tasks_list ORDER BY category"
        )
        return [row["category"] for row in cur.fetchall()]


# ============================================================
# Daily Log Queries
# ============================================================

def get_daily_log(db: DatabaseManager, target_date: date) -> list[dict]:
    """
    Get today's log entries joined with task names.

    If no entries exist for the target date, creates them automatically
    (all defaulting to status=FALSE).

    Returns:
        List of dicts: log_id, date, task_id, task_name, category, status.
    """
    _ensure_daily_entries(db, target_date)

    with db.cursor(dict_cursor=True) as cur:
        cur.execute(
            """
            SELECT dl.log_id, dl.date, dl.task_id, dl.status,
                   tl.task_name, tl.category
            FROM daily_log dl
            JOIN tasks_list tl ON dl.task_id = tl.task_id
            WHERE dl.date = %s AND tl.is_active = TRUE
            ORDER BY tl.category, tl.task_id
            """,
            (target_date,),
        )
        return cur.fetchall()


def _ensure_daily_entries(db: DatabaseManager, target_date: date) -> None:
    """
    Create daily_log rows for all active tasks on the given date
    if they don't already exist.
    """
    with db.transaction() as cur:
        cur.execute(
            """
            INSERT INTO daily_log (date, task_id, status)
            SELECT %s, task_id, FALSE
            FROM tasks_list
            WHERE is_active = TRUE
            ON CONFLICT (date, task_id) DO NOTHING
            """,
            (target_date,),
        )


def update_task_status(
    db: DatabaseManager,
    target_date: date,
    task_id: int,
    status: bool,
) -> None:
    """
    Update the completion status of a single task on a given date.

    Args:
        db: DatabaseManager instance.
        target_date: The date to update.
        task_id: The task to mark.
        status: True = done, False = not done.
    """
    with db.transaction() as cur:
        cur.execute(
            """
            UPDATE daily_log
            SET status = %s, updated_at = NOW()
            WHERE date = %s AND task_id = %s
            """,
            (status, target_date, task_id),
        )


# ============================================================
# Streak & Stats Calculation
# ============================================================

def calculate_daily_stats(db: DatabaseManager, target_date: date) -> dict:
    """
    Calculate completion stats for a single day and update streak_data.

    Returns:
        Dict with keys: total_completed, total_tasks, completion_rate,
        streak_count, is_streak_day.
    """
    with db.cursor(dict_cursor=True) as cur:
        # Count completed vs total for the day
        cur.execute(
            """
            SELECT
                COUNT(*) FILTER (WHERE dl.status = TRUE) AS completed,
                COUNT(*) AS total
            FROM daily_log dl
            JOIN tasks_list tl ON dl.task_id = tl.task_id
            WHERE dl.date = %s AND tl.is_active = TRUE
            """,
            (target_date,),
        )
        row = cur.fetchone()

    total_completed = row["completed"] if row else 0
    total_tasks = row["total"] if row else 0
    completion_rate = (
        total_completed / total_tasks if total_tasks > 0 else 0.0
    )

    # Determine streak — look at yesterday's streak_data
    yesterday = target_date - timedelta(days=1)
    prev_streak = _get_streak_count(db, yesterday)

    if completion_rate >= STREAK_THRESHOLD:
        streak_count = prev_streak + 1
    else:
        streak_count = 0

    # Upsert into streak_data
    with db.transaction() as cur:
        cur.execute(
            """
            INSERT INTO streak_data
                (date, total_tasks_completed, total_tasks,
                 completion_rate, streak_count, updated_at)
            VALUES (%s, %s, %s, %s, %s, NOW())
            ON CONFLICT (date) DO UPDATE SET
                total_tasks_completed = EXCLUDED.total_tasks_completed,
                total_tasks           = EXCLUDED.total_tasks,
                completion_rate       = EXCLUDED.completion_rate,
                streak_count          = EXCLUDED.streak_count,
                updated_at            = NOW()
            """,
            (target_date, total_completed, total_tasks,
             completion_rate, streak_count),
        )

    return {
        "total_completed": total_completed,
        "total_tasks": total_tasks,
        "completion_rate": completion_rate,
        "streak_count": streak_count,
        "is_streak_day": completion_rate >= STREAK_THRESHOLD,
    }


def _get_streak_count(db: DatabaseManager, target_date: date) -> int:
    """
    Get the streak count from streak_data for a specific date.

    Returns 0 if no entry exists.
    """
    with db.cursor(dict_cursor=True) as cur:
        cur.execute(
            "SELECT streak_count FROM streak_data WHERE date = %s",
            (target_date,),
        )
        row = cur.fetchone()
        return row["streak_count"] if row else 0


def get_current_streak(db: DatabaseManager) -> int:
    """
    Get the most recent streak count (from today or the last recorded day).

    Returns:
        Integer streak count.
    """
    with db.cursor(dict_cursor=True) as cur:
        cur.execute(
            "SELECT streak_count FROM streak_data "
            "ORDER BY date DESC LIMIT 1"
        )
        row = cur.fetchone()
        return row["streak_count"] if row else 0


def get_best_streak(db: DatabaseManager) -> int:
    """
    Get the highest streak ever achieved.

    Returns:
        Integer best streak count.
    """
    with db.cursor(dict_cursor=True) as cur:
        cur.execute(
            "SELECT COALESCE(MAX(streak_count), 0) AS best "
            "FROM streak_data"
        )
        row = cur.fetchone()
        return row["best"] if row else 0


def get_week_stats(db: DatabaseManager) -> list[dict]:
    """
    Get stats for the past 7 days.

    Returns:
        List of dicts: date, total_tasks_completed, total_tasks,
        completion_rate, streak_count.
    """
    week_ago = date.today() - timedelta(days=6)
    with db.cursor(dict_cursor=True) as cur:
        cur.execute(
            """
            SELECT date, total_tasks_completed, total_tasks,
                   completion_rate, streak_count
            FROM streak_data
            WHERE date >= %s
            ORDER BY date ASC
            """,
            (week_ago,),
        )
        return cur.fetchall()


def get_category_stats(
    db: DatabaseManager, target_date: date
) -> list[dict]:
    """
    Get per-category completion rates for a given date.

    Returns:
        List of dicts: category, completed, total, rate.
    """
    with db.cursor(dict_cursor=True) as cur:
        cur.execute(
            """
            SELECT
                tl.category,
                COUNT(*) FILTER (WHERE dl.status = TRUE) AS completed,
                COUNT(*) AS total
            FROM daily_log dl
            JOIN tasks_list tl ON dl.task_id = tl.task_id
            WHERE dl.date = %s AND tl.is_active = TRUE
            GROUP BY tl.category
            ORDER BY tl.category
            """,
            (target_date,),
        )
        rows = cur.fetchall()

    return [
        {
            "category": r["category"],
            "completed": r["completed"],
            "total": r["total"],
            "rate": r["completed"] / r["total"] if r["total"] > 0 else 0.0,
        }
        for r in rows
    ]
