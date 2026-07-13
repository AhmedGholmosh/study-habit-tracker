"""
database/connection.py — Centralized Database Connection Manager

Provides a thread-safe connection pool for PostgreSQL (Supabase).
All modules (desktop app, bot) import from here to share the same pool.

Usage:
    from database.connection import DatabaseManager

    db = DatabaseManager()
    with db.cursor() as cur:
        cur.execute("SELECT * FROM tasks_list")
        rows = cur.fetchall()
"""

import os
import time
import logging
from contextlib import contextmanager

import psycopg2
import psycopg2.pool
import psycopg2.extras
from dotenv import load_dotenv

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

# Load .env from the project root (two levels up from this file)
# This supports both running as a module and running directly.
_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
load_dotenv(os.path.join(_PROJECT_ROOT, ".env"))

logger = logging.getLogger("database.connection")

# Retry settings for transient connection errors
MAX_RETRIES = 3
RETRY_BACKOFF_BASE = 1.5  # seconds; each retry waits base^attempt


class DatabaseError(Exception):
    """Custom exception for database-related errors."""
    pass


class DatabaseManager:
    """
    Thread-safe PostgreSQL connection pool manager.

    Implements the Singleton pattern so every import shares one pool.
    Connections are obtained via the `cursor()` context manager, which
    automatically commits on success and rolls back on failure.
    """

    _instance = None  # Singleton instance
    _pool = None

    # --- Singleton --------------------------------------------------------

    def __new__(cls, *args, **kwargs):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance

    def __init__(self, min_connections: int = 1, max_connections: int = 5):
        """
        Initialize the connection pool (runs only once due to Singleton).

        Args:
            min_connections: Minimum number of connections kept alive.
            max_connections: Maximum number of connections in the pool.
        """
        if self._initialized:
            return
        self._initialized = True

        self._db_config = {
            "host": os.getenv("DB_HOST", "localhost"),
            "port": int(os.getenv("DB_PORT", "5432")),
            "dbname": os.getenv("DB_NAME", "postgres"),
            "user": os.getenv("DB_USER", "postgres"),
            "password": os.getenv("DB_PASSWORD", ""),
            "sslmode": "require",  # Supabase requires SSL
            "connect_timeout": 10,
        }

        self._min_conn = min_connections
        self._max_conn = max_connections
        self._create_pool()

    # --- Pool Management ---------------------------------------------------

    def _create_pool(self) -> None:
        """Create the threaded connection pool with retry logic."""
        for attempt in range(1, MAX_RETRIES + 1):
            try:
                self._pool = psycopg2.pool.ThreadedConnectionPool(
                    minconn=self._min_conn,
                    maxconn=self._max_conn,
                    **self._db_config,
                )
                logger.info(
                    "Database pool created — host=%s, db=%s",
                    self._db_config["host"],
                    self._db_config["dbname"],
                )
                return
            except psycopg2.OperationalError as exc:
                wait = RETRY_BACKOFF_BASE ** attempt
                logger.warning(
                    "Connection attempt %d/%d failed: %s. Retrying in %.1fs…",
                    attempt,
                    MAX_RETRIES,
                    exc,
                    wait,
                )
                if attempt == MAX_RETRIES:
                    raise DatabaseError(
                        f"Could not connect to database after {MAX_RETRIES} "
                        f"attempts. Check your .env credentials and network."
                    ) from exc
                time.sleep(wait)

    def _ensure_pool(self) -> None:
        """Recreate the pool if it was closed or lost."""
        if self._pool is None or self._pool.closed:
            logger.info("Pool is closed — recreating…")
            self._initialized = False
            self._create_pool()
            self._initialized = True

    # --- Public API --------------------------------------------------------

    @contextmanager
    def cursor(self, dict_cursor: bool = False):
        """
        Context manager that yields a database cursor.

        Automatically commits on clean exit, rolls back on exception,
        and always returns the connection to the pool.

        Args:
            dict_cursor: If True, returns rows as RealDictRow (dict-like).

        Yields:
            psycopg2 cursor object.

        Example:
            db = DatabaseManager()
            with db.cursor(dict_cursor=True) as cur:
                cur.execute("SELECT * FROM tasks_list WHERE is_active = TRUE")
                tasks = cur.fetchall()
        """
        self._ensure_pool()
        conn = None
        try:
            conn = self._pool.getconn()
            cursor_factory = (
                psycopg2.extras.RealDictCursor if dict_cursor else None
            )
            cur = conn.cursor(cursor_factory=cursor_factory)
            yield cur
            conn.commit()
        except psycopg2.Error as exc:
            if conn is not None:
                conn.rollback()
            logger.error("Database error: %s", exc)
            raise DatabaseError(str(exc)) from exc
        except Exception as exc:
            if conn is not None:
                conn.rollback()
            logger.error("Unexpected error during DB operation: %s", exc)
            raise
        finally:
            if conn is not None:
                self._pool.putconn(conn)

    @contextmanager
    def transaction(self, dict_cursor: bool = False):
        """
        Alias for cursor() — makes intent explicit when doing writes.

        Usage:
            with db.transaction() as cur:
                cur.execute("INSERT INTO …")
        """
        with self.cursor(dict_cursor=dict_cursor) as cur:
            yield cur

    def test_connection(self) -> bool:
        """
        Quick connectivity check.

        Returns:
            True if the database is reachable, False otherwise.
        """
        try:
            with self.cursor() as cur:
                cur.execute("SELECT 1")
                result = cur.fetchone()
                return result is not None and result[0] == 1
        except DatabaseError:
            return False

    def close(self) -> None:
        """Gracefully shut down the connection pool."""
        if self._pool is not None and not self._pool.closed:
            self._pool.closeall()
            logger.info("Database pool closed.")


# ---------------------------------------------------------------------------
# Module-level convenience functions
# ---------------------------------------------------------------------------

_manager = None


def _get_manager() -> DatabaseManager:
    """Lazy-init and return the global DatabaseManager singleton."""
    global _manager
    if _manager is None:
        _manager = DatabaseManager()
    return _manager


def get_connection():
    """
    Get a raw connection from the pool.

    Caller is responsible for committing/rolling back and calling
    release_connection() when done. Prefer `DatabaseManager.cursor()`
    for automatic resource management.
    """
    mgr = _get_manager()
    mgr._ensure_pool()
    return mgr._pool.getconn()


def release_connection(conn) -> None:
    """Return a connection obtained via get_connection() to the pool."""
    mgr = _get_manager()
    if mgr._pool is not None and not mgr._pool.closed:
        mgr._pool.putconn(conn)


# ---------------------------------------------------------------------------
# Quick self-test
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    db = DatabaseManager()
    if db.test_connection():
        print("✅ Database connection successful!")
    else:
        print("❌ Database connection FAILED. Check your .env file.")
