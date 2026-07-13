"""
desktop/app.py — Main Desktop Application

Entry point for the Study & Habit Tracker GUI.
Uses CustomTkinter for a modern, dark-mode interface with three tabs:
  1. Dashboard — Streak counter, progress, weekly stats.
  2. Manage Tasks — Add, edit, delete, toggle tasks.
  3. Daily View — Mark tasks done/not done for any date.

Usage:
    cd study-habit-tracker
    python -m desktop.app
"""

import sys
import os
import logging

# ── Ensure the project root is on sys.path so `database` imports work ──
_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

import customtkinter as ctk

from database.connection import DatabaseManager, DatabaseError
from desktop.components.dashboard import DashboardTab
from desktop.components.manage_tasks import ManageTasksTab
from desktop.components.daily_view import DailyViewTab

logger = logging.getLogger("desktop.app")

# ── Theme Configuration ──────────────────────────────────────
ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("dark-blue")

# ── Color Palette ────────────────────────────────────────────
CLR_SIDEBAR    = ("#E2E8F0", "#111827")
CLR_BG         = ("#F1F5F9", "#0F172A")
CLR_ACCENT     = ("#3B82F6", "#60A5FA")
CLR_TEXT_DIM   = ("#6B7280", "#9CA3AF")
CLR_TAB_BG     = ("#E2E8F0", "#1E293B")
CLR_TAB_SEL    = ("#3B82F6", "#60A5FA")

# Window dimensions
WIN_WIDTH  = 1050
WIN_HEIGHT = 720


class StudyTrackerApp(ctk.CTk):
    """
    Root window for the Study & Habit Tracker desktop application.
    """

    def __init__(self):
        super().__init__()

        # ── Window Setup ─────────────────────────────────────
        self.title("Study & Habit Tracker")
        self.geometry(f"{WIN_WIDTH}x{WIN_HEIGHT}")
        self.minsize(800, 550)
        self._center_window()

        # ── Database ─────────────────────────────────────────
        try:
            self.db = DatabaseManager()
            if not self.db.test_connection():
                raise DatabaseError("Connection test returned False.")
            logger.info("Database connected.")
        except DatabaseError as exc:
            from tkinter import messagebox
            messagebox.showerror(
                "Database Connection Error",
                f"Could not connect to the database.\n\n"
                f"Error: {exc}\n\n"
                f"Please check your .env file and internet connection.",
            )
            sys.exit(1)

        # ── Layout ───────────────────────────────────────────
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self._build_sidebar()
        self._build_main_area()

        # ── Graceful Shutdown ────────────────────────────────
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    # ══════════════════════════════════════════════════════════
    # Window Positioning
    # ══════════════════════════════════════════════════════════

    def _center_window(self) -> None:
        """Center the window on screen."""
        self.update_idletasks()
        screen_w = self.winfo_screenwidth()
        screen_h = self.winfo_screenheight()
        x = (screen_w - WIN_WIDTH) // 2
        y = (screen_h - WIN_HEIGHT) // 2
        self.geometry(f"{WIN_WIDTH}x{WIN_HEIGHT}+{x}+{y}")

    # ══════════════════════════════════════════════════════════
    # Sidebar
    # ══════════════════════════════════════════════════════════

    def _build_sidebar(self) -> None:
        """Create the left sidebar with branding and navigation info."""
        sidebar = ctk.CTkFrame(
            self, width=220, fg_color=CLR_SIDEBAR, corner_radius=0,
        )
        sidebar.grid(row=0, column=0, sticky="nsew")
        sidebar.grid_rowconfigure(4, weight=1)

        # App Icon / Title
        ctk.CTkLabel(
            sidebar, text="📚",
            font=ctk.CTkFont(size=48),
        ).grid(row=0, column=0, padx=20, pady=(30, 5))

        ctk.CTkLabel(
            sidebar, text="Study &\nHabit Tracker",
            font=ctk.CTkFont(size=18, weight="bold"),
            justify="center",
        ).grid(row=1, column=0, padx=20, pady=(0, 5))

        ctk.CTkLabel(
            sidebar, text="Track · Build · Achieve",
            font=ctk.CTkFont(size=11),
            text_color=CLR_TEXT_DIM,
        ).grid(row=2, column=0, padx=20, pady=(0, 25))

        # Separator
        sep = ctk.CTkFrame(sidebar, height=2, fg_color=CLR_TEXT_DIM)
        sep.grid(row=3, column=0, sticky="ew", padx=20, pady=(0, 15))

        # Spacer
        ctk.CTkFrame(sidebar, fg_color="transparent").grid(
            row=4, column=0, sticky="nsew"
        )

        # Status indicator
        self.lbl_db_status = ctk.CTkLabel(
            sidebar, text="● Connected",
            font=ctk.CTkFont(size=12),
            text_color=("#22C55E", "#4ADE80"),
        )
        self.lbl_db_status.grid(row=5, column=0, padx=20, pady=(0, 5))

        ctk.CTkLabel(
            sidebar, text="Cloud Database",
            font=ctk.CTkFont(size=10),
            text_color=CLR_TEXT_DIM,
        ).grid(row=6, column=0, padx=20, pady=(0, 20))

    # ══════════════════════════════════════════════════════════
    # Main Content Area (Tabview)
    # ══════════════════════════════════════════════════════════

    def _build_main_area(self) -> None:
        """Create the tabbed content area with all three views."""
        main = ctk.CTkFrame(self, fg_color=CLR_BG, corner_radius=0)
        main.grid(row=0, column=1, sticky="nsew")
        main.grid_columnconfigure(0, weight=1)
        main.grid_rowconfigure(0, weight=1)

        # Tab View
        self.tabview = ctk.CTkTabview(
            main,
            fg_color=CLR_BG,
            segmented_button_fg_color=CLR_TAB_BG,
            segmented_button_selected_color=CLR_TAB_SEL,
            segmented_button_selected_hover_color=("#2563EB", "#3B82F6"),
            segmented_button_unselected_hover_color=("#CBD5E1", "#334155"),
            corner_radius=12,
        )
        self.tabview.grid(row=0, column=0, sticky="nsew", padx=10, pady=10)

        # Create tabs
        tab_dashboard = self.tabview.add("📊 Dashboard")
        tab_manage    = self.tabview.add("📝 Manage Tasks")
        tab_daily     = self.tabview.add("📋 Daily View")

        # Configure each tab's grid
        for tab in (tab_dashboard, tab_manage, tab_daily):
            tab.grid_columnconfigure(0, weight=1)
            tab.grid_rowconfigure(0, weight=1)

        # ── Instantiate Tab Components ───────────────────────
        self.dashboard = DashboardTab(tab_dashboard, db=self.db)
        self.dashboard.grid(row=0, column=0, sticky="nsew")

        self.manage_tasks = ManageTasksTab(tab_manage, db=self.db)
        self.manage_tasks.grid(row=0, column=0, sticky="nsew")

        self.daily_view = DailyViewTab(
            tab_daily, db=self.db,
            on_data_changed=self._on_data_changed,
        )
        self.daily_view.grid(row=0, column=0, sticky="nsew")

        # Auto-refresh when switching tabs
        self.tabview.configure(command=self._on_tab_changed)

    # ══════════════════════════════════════════════════════════
    # Event Handlers
    # ══════════════════════════════════════════════════════════

    def _on_tab_changed(self) -> None:
        """Refresh the active tab when the user switches to it."""
        current = self.tabview.get()
        if "Dashboard" in current:
            self.dashboard.refresh()
        elif "Manage" in current:
            self.manage_tasks.refresh()
        elif "Daily" in current:
            self.daily_view.refresh()

    def _on_data_changed(self) -> None:
        """Called by DailyView when task statuses change — refreshes dashboard."""
        self.dashboard.refresh()

    def _on_close(self) -> None:
        """Gracefully shut down the database pool and close the app."""
        try:
            self.db.close()
        except Exception:
            pass
        self.destroy()


# ══════════════════════════════════════════════════════════════
# Entry Point
# ══════════════════════════════════════════════════════════════

def main():
    """Launch the Study & Habit Tracker desktop application."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s  %(levelname)-8s  %(name)s  %(message)s",
        datefmt="%H:%M:%S",
    )
    app = StudyTrackerApp()
    app.mainloop()


if __name__ == "__main__":
    main()
