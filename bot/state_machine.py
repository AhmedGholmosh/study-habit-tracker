"""
bot/state_machine.py — Conversation State Manager

Manages per-user conversation state for the WhatsApp bot.
State is persisted in the `bot_sessions` database table so the
bot survives restarts and works correctly across webhook calls.

States:
    IDLE            → No active conversation.
    ASKING_TASK_N   → Waiting for user response about task N.
    COMPLETE        → All tasks asked; session finished for today.
"""

import logging
from datetime import date
from typing import Optional

from database.connection import DatabaseManager, DatabaseError

logger = logging.getLogger("bot.state_machine")

# ── Constants ────────────────────────────────────────────────
STATE_IDLE     = "IDLE"
STATE_ASKING   = "ASKING_TASK"  # Appended with index: ASKING_TASK_0, etc.
STATE_COMPLETE = "COMPLETE"


class SessionData:
    """Data class representing a user's bot session."""

    def __init__(
        self,
        phone_number: str,
        current_state: str = STATE_IDLE,
        current_task_index: int = 0,
        session_date: Optional[date] = None,
    ):
        self.phone_number = phone_number
        self.current_state = current_state
        self.current_task_index = current_task_index
        self.session_date = session_date

    def __repr__(self) -> str:
        return (
            f"SessionData(phone={self.phone_number}, "
            f"state={self.current_state}, "
            f"task_idx={self.current_task_index}, "
            f"date={self.session_date})"
        )


class StateMachine:
    """
    Database-backed state machine for WhatsApp bot conversations.

    Each user (identified by phone number) has exactly one session row
    in `bot_sessions`. The state machine reads and writes this row to
    track which task the bot is currently asking about.
    """

    def __init__(self, db: DatabaseManager):
        self.db = db

    # ══════════════════════════════════════════════════════════
    # Session CRUD
    # ══════════════════════════════════════════════════════════

    def get_session(self, phone: str) -> SessionData:
        """
        Retrieve the current session for a phone number.
        Creates a new IDLE session if none exists.

        Args:
            phone: WhatsApp phone number (e.g. 'whatsapp:+201234567890').

        Returns:
            SessionData with the current state.
        """
        with self.db.cursor(dict_cursor=True) as cur:
            cur.execute(
                "SELECT phone_number, current_state, current_task_index, "
                "session_date FROM bot_sessions WHERE phone_number = %s",
                (phone,),
            )
            row = cur.fetchone()

        if row is None:
            # Create a fresh session
            session = SessionData(phone_number=phone)
            self._upsert_session(session)
            return session

        return SessionData(
            phone_number=row["phone_number"],
            current_state=row["current_state"],
            current_task_index=row["current_task_index"],
            session_date=row["session_date"],
        )

    def _upsert_session(self, session: SessionData) -> None:
        """Insert or update the session row in the database."""
        with self.db.transaction() as cur:
            cur.execute(
                """
                INSERT INTO bot_sessions
                    (phone_number, current_state, current_task_index,
                     session_date, updated_at)
                VALUES (%s, %s, %s, %s, NOW())
                ON CONFLICT (phone_number) DO UPDATE SET
                    current_state      = EXCLUDED.current_state,
                    current_task_index = EXCLUDED.current_task_index,
                    session_date       = EXCLUDED.session_date,
                    updated_at         = NOW()
                """,
                (
                    session.phone_number,
                    session.current_state,
                    session.current_task_index,
                    session.session_date,
                ),
            )

    def update_state(
        self,
        phone: str,
        new_state: str,
        task_index: int = 0,
        session_date: Optional[date] = None,
    ) -> None:
        """
        Transition the user to a new state.

        Args:
            phone: WhatsApp phone number.
            new_state: The new state string.
            task_index: Index of the task being asked (0-based).
            session_date: The date this session is tracking.
        """
        session = SessionData(
            phone_number=phone,
            current_state=new_state,
            current_task_index=task_index,
            session_date=session_date,
        )
        self._upsert_session(session)
        logger.info(
            "State transition: %s → %s (task_idx=%d, date=%s)",
            phone, new_state, task_index, session_date,
        )

    def reset_session(self, phone: str) -> None:
        """Reset a user's session back to IDLE."""
        self.update_state(phone, STATE_IDLE, task_index=0, session_date=None)
        logger.info("Session reset for %s", phone)

    # ══════════════════════════════════════════════════════════
    # State Helpers
    # ══════════════════════════════════════════════════════════

    def start_daily_session(self, phone: str, today: date) -> None:
        """
        Begin a new daily check-in session.

        Sets state to ASKING_TASK_0 and records today's date.

        Args:
            phone: WhatsApp phone number.
            today: Today's date.
        """
        self.update_state(
            phone,
            new_state=f"{STATE_ASKING}_0",
            task_index=0,
            session_date=today,
        )

    def advance_to_next_task(self, phone: str, next_index: int, today: date) -> None:
        """
        Move to the next task question.

        Args:
            phone: WhatsApp phone number.
            next_index: The 0-based index of the next task.
            today: Session date.
        """
        self.update_state(
            phone,
            new_state=f"{STATE_ASKING}_{next_index}",
            task_index=next_index,
            session_date=today,
        )

    def complete_session(self, phone: str, today: date) -> None:
        """
        Mark the session as complete for today.

        Args:
            phone: WhatsApp phone number.
            today: Session date.
        """
        self.update_state(
            phone,
            new_state=STATE_COMPLETE,
            task_index=0,
            session_date=today,
        )

    def is_asking(self, session: SessionData) -> bool:
        """Check if the session is currently asking about a task."""
        return session.current_state.startswith(STATE_ASKING)

    def is_idle(self, session: SessionData) -> bool:
        """Check if the session is idle (no active conversation)."""
        return session.current_state == STATE_IDLE

    def is_complete(self, session: SessionData) -> bool:
        """Check if the session is complete for today."""
        return session.current_state == STATE_COMPLETE
