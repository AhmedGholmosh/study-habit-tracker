"""
Database package for Study & Habit Tracker.

Provides connection pooling, schema management, and seed data utilities.
"""

from database.connection import get_connection, release_connection, DatabaseManager

__all__ = ["get_connection", "release_connection", "DatabaseManager"]
