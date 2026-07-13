"""
bot/bot.py — Telegram Study & Habit Tracker Bot (Task-by-Task Flow)

A Telegram bot that:
  1. At the scheduled time (or via /test_poll), fetches all active tasks.
  2. Asks about each task ONE AT A TIME: "Did you complete: [Task Name]?"
  3. Waits for Yes/No reply, updates that specific task in daily_log.
  4. Advances to the next task until all are done, then sends a summary.
  5. Uses the StateMachine (DB-backed) so state survives restarts.

Usage:
    cd study-habit-tracker
    python -m bot.bot
"""

import os
import sys
import time
import logging
import threading
from datetime import date

import telebot
import schedule
from dotenv import load_dotenv

# ── Ensure project root is on sys.path ───────────────────────
_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

load_dotenv(os.path.join(_PROJECT_ROOT, ".env"))

from database.connection import DatabaseManager, DatabaseError
from desktop.utils.helpers import (
    get_active_tasks,
    get_current_streak,
    get_best_streak,
    update_task_status,
    calculate_daily_stats,
    _ensure_daily_entries,
)
from bot.state_machine import StateMachine

logger = logging.getLogger("bot.bot")

# ══════════════════════════════════════════════════════════════
# Configuration
# ══════════════════════════════════════════════════════════════

TOKEN          = os.getenv("TELEGRAM_BOT_TOKEN", "")
TIMEZONE       = os.getenv("TIMEZONE", "Africa/Cairo")
TRIGGER_HOUR   = int(os.getenv("DAILY_TRIGGER_HOUR", "22"))
TRIGGER_MINUTE = int(os.getenv("DAILY_TRIGGER_MINUTE", "0"))

if not TOKEN:
    print("[FATAL] TELEGRAM_BOT_TOKEN not found in .env file.")
    sys.exit(1)

# ── Accepted Yes/No inputs (English + Arabic) ────────────────
YES_INPUTS = {"yes", "y", "yeah", "yep", "yea", "done", "1", "true",
              "اه", "آه", "نعم", "ايوه", "ايوا", "تمام"}
NO_INPUTS  = {"no", "n", "nope", "nah", "not", "0", "false", "skip",
              "لا", "لأ", "مش", "لسه"}

# ══════════════════════════════════════════════════════════════
# Global State
# ══════════════════════════════════════════════════════════════

bot = telebot.TeleBot(TOKEN)
db: DatabaseManager = None  # type: ignore
sm: StateMachine = None     # type: ignore

# Registered Telegram chat IDs (for scheduled messages).
registered_chats: set[int] = set()


# ══════════════════════════════════════════════════════════════
# Initialization
# ══════════════════════════════════════════════════════════════

def init_db() -> None:
    """Initialize database, state machine, and load registered chats."""
    global db, sm
    try:
        db = DatabaseManager()
        if not db.test_connection():
            raise DatabaseError("Connection test returned False.")
        sm = StateMachine(db)
        logger.info("Database and state machine initialized.")
        _load_registered_chats()
    except DatabaseError as exc:
        logger.error("Database connection failed: %s", exc)
        print(f"[FATAL] Database error: {exc}")
        print("   -> Check your .env Supabase credentials.")
        sys.exit(1)


def _load_registered_chats() -> None:
    """Load previously registered Telegram chat IDs from bot_sessions."""
    global registered_chats
    try:
        with db.cursor(dict_cursor=True) as cur:
            cur.execute("SELECT phone_number FROM bot_sessions")
            rows = cur.fetchall()
            for row in rows:
                try:
                    registered_chats.add(int(row["phone_number"]))
                except (ValueError, TypeError):
                    pass
        logger.info("Loaded %d registered chat(s).", len(registered_chats))
    except DatabaseError as exc:
        logger.warning("Could not load registered chats: %s", exc)


def _register_chat(chat_id: int) -> None:
    """Ensure a chat ID is tracked for scheduled messages."""
    registered_chats.add(chat_id)
    # The state machine's get_session() auto-creates a row if missing,
    # so just calling it is enough to register.
    sm.get_session(str(chat_id))
    logger.info("Chat %d registered.", chat_id)


# ══════════════════════════════════════════════════════════════
# Message Builders
# ══════════════════════════════════════════════════════════════

def build_task_question(task_name: str, index: int, total: int) -> str:
    """Format the question for a single task."""
    num = index + 1
    return (
        f"📝 *Task {num}/{total}:*\n\n"
        f"Did you complete: *{task_name}*?\n\n"
        f"Reply *Yes* ✅ or *No* ❌"
    )


def build_summary(stats: dict, today: date) -> str:
    """Build the final daily summary after all tasks are answered."""
    completed = stats["total_completed"]
    total = stats["total_tasks"]
    pct = int(stats["completion_rate"] * 100)
    streak = stats["streak_count"]

    if stats["is_streak_day"]:
        streak_line = f"🔥 Current streak: *{streak} day{'s' if streak != 1 else ''}!*"
        footer = "Keep it up! 💪"
    else:
        streak_line = "💔 Streak broken. Tomorrow is a new day!"
        footer = "Consistency beats perfection. 🌱"

    return (
        f"📊 *Daily Summary — {today.strftime('%d %b %Y')}*\n\n"
        f"✅ Completed: *{completed}/{total}* ({pct}%)\n"
        f"{streak_line}\n\n"
        f"{footer}"
    )


# ══════════════════════════════════════════════════════════════
# Core Flow: Start a Task-by-Task Session
# ══════════════════════════════════════════════════════════════

def start_task_session(chat_id: int, test_mode: bool = False) -> None:
    """
    Begin a task-by-task check-in session for a user.

    1. Ensures daily_log entries exist for today.
    2. Fetches active tasks.
    3. Sends the first task question.
    4. Sets state to ASKING_TASK_0.

    Args:
        chat_id: Telegram chat ID.
        test_mode: If True, prefix messages with [TEST MODE].
    """
    today = date.today()
    user_key = str(chat_id)

    # Check if already completed today
    session = sm.get_session(user_key)
    if sm.is_complete(session) and session.session_date == today:
        bot.send_message(
            chat_id,
            "✅ You've already completed today's check-in!\n\n"
            "Use /status to view your stats, or wait for tomorrow's check-in.",
        )
        return

    # Ensure daily_log rows exist
    try:
        _ensure_daily_entries(db, today)
        tasks = get_active_tasks(db)
    except DatabaseError as exc:
        logger.error("DB error starting session: %s", exc)
        bot.send_message(chat_id, "⚠️ Database error. Please try again.")
        return

    if not tasks:
        bot.send_message(
            chat_id,
            "⚠️ No active tasks found!\n"
            "Add tasks using the Desktop app first.",
        )
        return

    total = len(tasks)
    prefix = "🧪 *[TEST MODE]*\n\n" if test_mode else ""

    # Send greeting + first task question
    greeting = (
        f"{prefix}"
        f"🌙 *Check-in time!*\n\n"
        f"Let's review your *{total}* tasks for today "
        f"({today.strftime('%d %b %Y')}).\n\n"
    )
    first_question = build_task_question(tasks[0]["task_name"], 0, total)
    bot.send_message(chat_id, greeting + first_question, parse_mode="Markdown")

    # Set state: asking about task 0
    sm.start_daily_session(user_key, today)
    logger.info("Session started for chat %d — %d tasks.", chat_id, total)


# ══════════════════════════════════════════════════════════════
# Core Flow: Process a Yes/No Reply
# ══════════════════════════════════════════════════════════════

def process_task_reply(chat_id: int, reply: str) -> None:
    """
    Process a Yes/No reply for the current task in the session.

    1. Determines which task is being asked about (from state machine).
    2. Updates that specific task in daily_log.
    3. Either advances to the next task or finalizes with a summary.

    Args:
        chat_id: Telegram chat ID.
        reply: The user's lowercased reply text.
    """
    user_key = str(chat_id)
    session = sm.get_session(user_key)
    today = session.session_date or date.today()

    # Fetch tasks
    try:
        tasks = get_active_tasks(db)
    except DatabaseError as exc:
        logger.error("DB error fetching tasks: %s", exc)
        bot.send_message(chat_id, "⚠️ Database error. Please try again.")
        return

    if not tasks:
        bot.send_message(chat_id, "⚠️ No active tasks found.")
        sm.reset_session(user_key)
        return

    task_index = session.current_task_index
    total_tasks = len(tasks)

    # Safety check
    if task_index >= total_tasks:
        _finalize_session(chat_id, today)
        return

    current_task = tasks[task_index]

    # ── Parse Yes/No ─────────────────────────────────────────
    if reply in YES_INPUTS:
        status = True
        reaction = "✅ Great job!"
    elif reply in NO_INPUTS:
        status = False
        reaction = "📝 Noted."
    else:
        # Invalid input — re-ask the same task
        bot.send_message(
            chat_id,
            f"🤔 I didn't understand that.\n\n"
            f"Please reply *Yes* ✅ or *No* ❌ for:\n"
            f"*{current_task['task_name']}*",
            parse_mode="Markdown",
        )
        return

    # ── Update this specific task in daily_log ────────────────
    try:
        update_task_status(db, today, current_task["task_id"], status)
        logger.info(
            "Task '%s' -> %s (chat %d, date %s)",
            current_task["task_name"],
            "DONE" if status else "NOT DONE",
            chat_id,
            today,
        )
    except DatabaseError as exc:
        logger.error("Failed to update task: %s", exc)
        bot.send_message(chat_id, "⚠️ Database error. Please try again.")
        return

    # ── Advance or Finalize ──────────────────────────────────
    next_index = task_index + 1

    if next_index < total_tasks:
        # Send reaction + next task question
        next_task = tasks[next_index]
        question = build_task_question(
            next_task["task_name"], next_index, total_tasks
        )
        bot.send_message(
            chat_id,
            f"{reaction}\n\n{question}",
            parse_mode="Markdown",
        )
        sm.advance_to_next_task(user_key, next_index, today)
    else:
        # All tasks answered — finalize
        _finalize_session(chat_id, today, reaction_prefix=reaction)


def _finalize_session(
    chat_id: int, today: date, reaction_prefix: str = ""
) -> None:
    """Calculate stats, update streak, send summary, complete session."""
    user_key = str(chat_id)
    try:
        stats = calculate_daily_stats(db, today)
        summary = build_summary(stats, today)

        msg = f"{reaction_prefix}\n\n{summary}" if reaction_prefix else summary
        bot.send_message(chat_id, msg, parse_mode="Markdown")

        sm.complete_session(user_key, today)
        logger.info(
            "Session complete for chat %d — streak: %d",
            chat_id, stats["streak_count"],
        )
    except DatabaseError as exc:
        logger.error("Finalization error: %s", exc)
        bot.send_message(chat_id, "⚠️ Error calculating summary.")
        sm.reset_session(user_key)


# ══════════════════════════════════════════════════════════════
# Telegram Command Handlers
# ══════════════════════════════════════════════════════════════

@bot.message_handler(commands=["start", "help"])
def handle_start(message):
    """/start or /help — Register and show welcome."""
    chat_id = message.chat.id
    user_name = message.from_user.first_name or "there"
    _register_chat(chat_id)

    try:
        streak = get_current_streak(db)
        best = get_best_streak(db)
        tasks = get_active_tasks(db)
        task_list = "\n".join(
            f"   • {t['task_name']} _({t['category']})_" for t in tasks
        )
        if not task_list:
            task_list = "   (none — add tasks via the Desktop app)"
    except DatabaseError:
        streak, best = 0, 0
        task_list = "   (could not load)"

    welcome = (
        f"Welcome {user_name}! 👋\n\n"
        f"I'm your *Study & Habit Tracker* bot.\n\n"
        f"📊 *Your Stats:*\n"
        f"   🔥 Current streak: *{streak}* days\n"
        f"   🏆 Best streak: *{best}* days\n\n"
        f"📝 *Your Tasks:*\n{task_list}\n\n"
        f"⏰ I'll ask about *each task* every day at "
        f"*{TRIGGER_HOUR}:{TRIGGER_MINUTE:02d}*.\n\n"
        f"*Commands:*\n"
        f"   /test\\_poll — Start check-in now\n"
        f"   /status — View your stats\n"
        f"   /reset — Reset today's session\n\n"
        f"Let's build that streak! 💪"
    )
    bot.send_message(chat_id, welcome, parse_mode="Markdown")


@bot.message_handler(commands=["status"])
def handle_status(message):
    """/status — Show today's progress and streak."""
    chat_id = message.chat.id
    try:
        streak = get_current_streak(db)
        best = get_best_streak(db)
        tasks = get_active_tasks(db)
        task_names = "\n".join(
            f"   • {t['task_name']} ({t['category']})" for t in tasks
        )
        if not task_names:
            task_names = "   (no active tasks)"

        status_msg = (
            f"📊 *Daily Status*\n\n"
            f"🔥 Current streak: *{streak}* days\n"
            f"🏆 Best streak: *{best}* days\n\n"
            f"📝 *Active Tasks:*\n{task_names}"
        )
        bot.send_message(chat_id, status_msg, parse_mode="Markdown")
    except DatabaseError as exc:
        logger.error("Status query failed: %s", exc)
        bot.send_message(chat_id, "⚠️ Database error. Please try again.")


@bot.message_handler(commands=["test_poll"])
def handle_test_poll(message):
    """/test_poll — Immediately start a task-by-task check-in (test mode)."""
    chat_id = message.chat.id
    logger.info("/test_poll triggered by chat %d", chat_id)
    _register_chat(chat_id)

    # Reset any existing session so we can re-test
    sm.reset_session(str(chat_id))
    start_task_session(chat_id, test_mode=True)


@bot.message_handler(commands=["reset"])
def handle_reset(message):
    """/reset — Reset today's session so you can redo the check-in."""
    chat_id = message.chat.id
    sm.reset_session(str(chat_id))
    bot.send_message(
        chat_id,
        "🔄 Session reset. Use /test\\_poll to start a new check-in.",
        parse_mode="Markdown",
    )


# ══════════════════════════════════════════════════════════════
# Free-Text Handler (Yes/No Replies)
# ══════════════════════════════════════════════════════════════

@bot.message_handler(func=lambda message: True)
def handle_response(message):
    """
    Handle free-text replies.
    Routes to the state machine based on the user's current session state.
    """
    chat_id = message.chat.id
    text = (message.text or "").strip().lower()
    user_key = str(chat_id)

    # Ensure registered
    if chat_id not in registered_chats:
        _register_chat(chat_id)

    # Look up session state
    try:
        session = sm.get_session(user_key)
    except DatabaseError as exc:
        logger.error("DB error fetching session: %s", exc)
        bot.send_message(chat_id, "⚠️ Database error. Please try again.")
        return

    # ── Currently asking about a task → process the reply ────
    if sm.is_asking(session):
        process_task_reply(chat_id, text)
        return

    # ── Completed today → inform user ────────────────────────
    if sm.is_complete(session) and session.session_date == date.today():
        bot.send_message(
            chat_id,
            "✅ You've already completed today's check-in!\n\n"
            "Use /status to see your stats, or /reset to redo it.",
        )
        return

    # ── IDLE → not in a session ──────────────────────────────
    bot.send_message(
        chat_id,
        "🤔 No active check-in right now.\n\n"
        "Use /test\\_poll to start one, or wait for the scheduled time.\n"
        "Use /status to check your streak.",
        parse_mode="Markdown",
    )


# ══════════════════════════════════════════════════════════════
# Scheduled Daily Trigger
# ══════════════════════════════════════════════════════════════

def send_daily_checkin() -> None:
    """Scheduled job: starts a task-by-task session for all registered chats."""
    logger.info("=== Daily trigger fired for %s ===", date.today())

    if not registered_chats:
        logger.warning("No registered chats — skipping.")
        return

    for chat_id in registered_chats.copy():
        try:
            start_task_session(chat_id, test_mode=False)
        except Exception as exc:
            logger.error("Failed to start session for chat %d: %s", chat_id, exc)


# ══════════════════════════════════════════════════════════════
# Schedule Timer Thread
# ══════════════════════════════════════════════════════════════

def run_scheduler() -> None:
    """Background thread: checks for pending schedule jobs every 30s."""
    trigger_time = f"{TRIGGER_HOUR:02d}:{TRIGGER_MINUTE:02d}"
    schedule.every().day.at(trigger_time).do(send_daily_checkin)
    logger.info("Scheduler armed — daily trigger at %s.", trigger_time)

    while True:
        schedule.run_pending()
        time.sleep(30)


# ══════════════════════════════════════════════════════════════
# Entry Point
# ══════════════════════════════════════════════════════════════

def main():
    """Start the Telegram bot with concurrent polling + scheduling."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s  %(levelname)-8s  %(name)s  %(message)s",
        datefmt="%H:%M:%S",
    )

    print()
    print("=" * 50)
    print("  Study & Habit Tracker -- Telegram Bot")
    print("  (Task-by-Task Sequential Flow)")
    print("=" * 50)
    print(f"  Timezone  : {TIMEZONE}")
    print(f"  Trigger   : {TRIGGER_HOUR}:{TRIGGER_MINUTE:02d}")
    print(f"  Bot Token : {TOKEN[:10]}...")
    print("=" * 50)
    print()

    # Step 1: Connect to database
    print("[1/3] Connecting to database...")
    init_db()
    print(f"  [OK] Connected. {len(registered_chats)} registered chat(s).")

    # Step 2: Start scheduler thread
    print("[2/3] Starting scheduler thread...")
    scheduler_thread = threading.Thread(
        target=run_scheduler, daemon=True, name="SchedulerThread"
    )
    scheduler_thread.start()
    print(f"  [OK] Daily trigger armed at {TRIGGER_HOUR}:{TRIGGER_MINUTE:02d}.")

    # Step 3: Start Telegram polling
    print("[3/3] Starting Telegram polling...")
    print()
    print("  Bot is LIVE. Send /start in Telegram to begin.")
    print("  Use /test_poll to test the task-by-task flow.")
    print("  Press Ctrl+C to stop.")
    print()

    try:
        bot.infinity_polling(timeout=30, long_polling_timeout=20)
    except KeyboardInterrupt:
        pass
    finally:
        if db:
            db.close()
        print("\n[STOP] Bot stopped.\n")


if __name__ == "__main__":
    main()
