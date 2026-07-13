"""
desktop/components/dashboard.py — Dashboard Tab

Displays the current streak, today's progress, weekly stats,
and per-category completion breakdown. Auto-refreshes when the
tab becomes visible.
"""

import logging
from datetime import date

import customtkinter as ctk

from database.connection import DatabaseManager, DatabaseError
from desktop.utils.helpers import (
    format_date,
    get_current_streak,
    get_best_streak,
    get_daily_log,
    get_week_stats,
    get_category_stats,
    calculate_daily_stats,
)

logger = logging.getLogger("desktop.dashboard")

# ── Color Palette ──────────────────────────────────────────────
CLR_BG_CARD    = ("#F0F0F0", "#1E1E2E")   # (light, dark)
CLR_ACCENT     = ("#3B82F6", "#60A5FA")    # Blue accent
CLR_STREAK     = ("#F97316", "#FB923C")    # Orange for streak fire
CLR_GREEN      = ("#22C55E", "#4ADE80")    # Success green
CLR_RED        = ("#EF4444", "#F87171")    # Incomplete red
CLR_TEXT_DIM   = ("#6B7280", "#9CA3AF")    # Dimmed text
CLR_PROGRESS   = ("#3B82F6", "#818CF8")    # Progress bar fill


class DashboardTab(ctk.CTkFrame):
    """
    Main dashboard view showing streak counter, daily progress,
    weekly overview, and category breakdown.
    """

    def __init__(self, master, db: DatabaseManager, **kwargs):
        super().__init__(master, fg_color="transparent", **kwargs)
        self.db = db
        self._build_ui()
        self.refresh()

    # ── UI Construction ──────────────────────────────────────

    def _build_ui(self) -> None:
        """Build the dashboard layout with grid geometry."""
        self.grid_columnconfigure(0, weight=1)
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(1, weight=1)

        # ── Row 0: Header ────────────────────────────────────
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.grid(row=0, column=0, columnspan=2, sticky="ew",
                    padx=20, pady=(20, 10))
        header.grid_columnconfigure(1, weight=1)

        self.lbl_title = ctk.CTkLabel(
            header, text="📊  Dashboard",
            font=ctk.CTkFont(size=24, weight="bold"),
        )
        self.lbl_title.grid(row=0, column=0, sticky="w")

        self.lbl_date = ctk.CTkLabel(
            header, text="",
            font=ctk.CTkFont(size=14),
            text_color=CLR_TEXT_DIM,
        )
        self.lbl_date.grid(row=0, column=1, sticky="e")

        btn_refresh = ctk.CTkButton(
            header, text="⟳  Refresh", width=100,
            fg_color=CLR_ACCENT, hover_color=("#2563EB", "#3B82F6"),
            command=self.refresh,
        )
        btn_refresh.grid(row=0, column=2, sticky="e", padx=(10, 0))

        # ── Row 1 Left: Streak + Progress ────────────────────
        left_col = ctk.CTkFrame(self, fg_color="transparent")
        left_col.grid(row=1, column=0, sticky="nsew", padx=(20, 10), pady=10)
        left_col.grid_columnconfigure(0, weight=1)
        left_col.grid_rowconfigure(2, weight=1)

        # Streak Card
        self.streak_card = self._make_card(left_col)
        self.streak_card.grid(row=0, column=0, sticky="ew", pady=(0, 10))

        self.lbl_streak_icon = ctk.CTkLabel(
            self.streak_card, text="🔥",
            font=ctk.CTkFont(size=48),
        )
        self.lbl_streak_icon.pack(pady=(15, 0))

        self.lbl_streak_count = ctk.CTkLabel(
            self.streak_card, text="0",
            font=ctk.CTkFont(size=56, weight="bold"),
            text_color=CLR_STREAK,
        )
        self.lbl_streak_count.pack()

        self.lbl_streak_label = ctk.CTkLabel(
            self.streak_card, text="Day Streak",
            font=ctk.CTkFont(size=16),
            text_color=CLR_TEXT_DIM,
        )
        self.lbl_streak_label.pack(pady=(0, 5))

        self.lbl_best_streak = ctk.CTkLabel(
            self.streak_card, text="Best: 0 days",
            font=ctk.CTkFont(size=12),
            text_color=CLR_TEXT_DIM,
        )
        self.lbl_best_streak.pack(pady=(0, 15))

        # Today's Progress Card
        self.progress_card = self._make_card(left_col)
        self.progress_card.grid(row=1, column=0, sticky="ew", pady=(0, 10))

        ctk.CTkLabel(
            self.progress_card, text="Today's Progress",
            font=ctk.CTkFont(size=16, weight="bold"),
        ).pack(pady=(15, 5))

        self.lbl_progress_text = ctk.CTkLabel(
            self.progress_card, text="0 / 0 tasks completed",
            font=ctk.CTkFont(size=14),
            text_color=CLR_TEXT_DIM,
        )
        self.lbl_progress_text.pack(pady=(0, 5))

        self.progress_bar = ctk.CTkProgressBar(
            self.progress_card, width=250, height=20,
            progress_color=CLR_PROGRESS,
            corner_radius=10,
        )
        self.progress_bar.pack(pady=(0, 5))
        self.progress_bar.set(0)

        self.lbl_progress_pct = ctk.CTkLabel(
            self.progress_card, text="0%",
            font=ctk.CTkFont(size=28, weight="bold"),
            text_color=CLR_GREEN,
        )
        self.lbl_progress_pct.pack(pady=(0, 15))

        # Spacer
        ctk.CTkFrame(left_col, fg_color="transparent", height=0).grid(
            row=2, column=0, sticky="nsew"
        )

        # ── Row 1 Right: Category Breakdown + Weekly ─────────
        right_col = ctk.CTkFrame(self, fg_color="transparent")
        right_col.grid(row=1, column=1, sticky="nsew", padx=(10, 20), pady=10)
        right_col.grid_columnconfigure(0, weight=1)
        right_col.grid_rowconfigure(1, weight=1)

        # Category Breakdown Card
        self.category_card = self._make_card(right_col)
        self.category_card.grid(row=0, column=0, sticky="ew", pady=(0, 10))

        ctk.CTkLabel(
            self.category_card, text="📂  Category Breakdown",
            font=ctk.CTkFont(size=16, weight="bold"),
        ).pack(pady=(15, 10), padx=15, anchor="w")

        self.category_container = ctk.CTkFrame(
            self.category_card, fg_color="transparent"
        )
        self.category_container.pack(
            fill="x", padx=15, pady=(0, 15)
        )

        # Weekly Overview Card
        self.weekly_card = self._make_card(right_col)
        self.weekly_card.grid(row=1, column=0, sticky="nsew")

        ctk.CTkLabel(
            self.weekly_card, text="📅  This Week",
            font=ctk.CTkFont(size=16, weight="bold"),
        ).pack(pady=(15, 10), padx=15, anchor="w")

        self.weekly_container = ctk.CTkScrollableFrame(
            self.weekly_card, fg_color="transparent",
        )
        self.weekly_container.pack(
            fill="both", expand=True, padx=15, pady=(0, 15)
        )

    # ── Helpers ───────────────────────────────────────────────

    def _make_card(self, parent) -> ctk.CTkFrame:
        """Create a styled card frame."""
        return ctk.CTkFrame(
            parent, fg_color=CLR_BG_CARD, corner_radius=16,
        )

    # ── Data Refresh ─────────────────────────────────────────

    def refresh(self) -> None:
        """Reload all dashboard data from the database."""
        try:
            self._refresh_data()
        except DatabaseError as exc:
            logger.error("Dashboard refresh failed: %s", exc)

    def _refresh_data(self) -> None:
        """Internal refresh — queries DB and updates widgets."""
        today = date.today()

        # Header date
        self.lbl_date.configure(text=format_date(today))

        # Streak
        streak = get_current_streak(self.db)
        best = get_best_streak(self.db)
        self.lbl_streak_count.configure(text=str(streak))
        self.lbl_best_streak.configure(text=f"Best: {best} days")

        # Today's progress
        log = get_daily_log(self.db, today)
        done = sum(1 for entry in log if entry["status"])
        total = len(log)
        rate = done / total if total > 0 else 0.0

        self.lbl_progress_text.configure(
            text=f"{done} / {total} tasks completed"
        )
        self.progress_bar.set(rate)
        pct = int(rate * 100)
        self.lbl_progress_pct.configure(
            text=f"{pct}%",
            text_color=CLR_GREEN if rate >= 0.8 else CLR_RED,
        )

        # Category breakdown
        self._render_categories(today)

        # Weekly overview
        self._render_weekly()

    def _render_categories(self, target_date: date) -> None:
        """Render per-category progress bars."""
        # Clear old widgets
        for widget in self.category_container.winfo_children():
            widget.destroy()

        stats = get_category_stats(self.db, target_date)
        if not stats:
            ctk.CTkLabel(
                self.category_container,
                text="No data for today yet.",
                text_color=CLR_TEXT_DIM,
                font=ctk.CTkFont(size=13),
            ).pack(pady=5)
            return

        for i, cat in enumerate(stats):
            row_frame = ctk.CTkFrame(
                self.category_container, fg_color="transparent"
            )
            row_frame.pack(fill="x", pady=3)
            row_frame.grid_columnconfigure(1, weight=1)

            # Category label
            ctk.CTkLabel(
                row_frame,
                text=f"{cat['category']}",
                font=ctk.CTkFont(size=13, weight="bold"),
                width=120, anchor="w",
            ).grid(row=0, column=0, sticky="w")

            # Progress bar
            bar = ctk.CTkProgressBar(
                row_frame, height=14, corner_radius=7,
                progress_color=CLR_GREEN if cat["rate"] >= 0.8 else CLR_ACCENT,
            )
            bar.grid(row=0, column=1, sticky="ew", padx=(10, 10))
            bar.set(cat["rate"])

            # Fraction label
            ctk.CTkLabel(
                row_frame,
                text=f"{cat['completed']}/{cat['total']}",
                font=ctk.CTkFont(size=12),
                text_color=CLR_TEXT_DIM,
                width=40,
            ).grid(row=0, column=2, sticky="e")

    def _render_weekly(self) -> None:
        """Render the weekly overview rows."""
        for widget in self.weekly_container.winfo_children():
            widget.destroy()

        week = get_week_stats(self.db)
        if not week:
            ctk.CTkLabel(
                self.weekly_container,
                text="No weekly data yet. Complete today's tasks!",
                text_color=CLR_TEXT_DIM,
                font=ctk.CTkFont(size=13),
            ).pack(pady=10)
            return

        for day in week:
            row = ctk.CTkFrame(
                self.weekly_container, fg_color="transparent"
            )
            row.pack(fill="x", pady=2)
            row.grid_columnconfigure(1, weight=1)

            # Date
            d = day["date"]
            day_str = d.strftime("%a %d")
            ctk.CTkLabel(
                row, text=day_str,
                font=ctk.CTkFont(size=12, weight="bold"),
                width=60, anchor="w",
            ).grid(row=0, column=0, sticky="w")

            # Mini progress bar
            bar = ctk.CTkProgressBar(
                row, height=10, corner_radius=5,
                progress_color=(
                    CLR_GREEN if day["completion_rate"] >= 0.8
                    else CLR_RED
                ),
            )
            bar.grid(row=0, column=1, sticky="ew", padx=(5, 5))
            bar.set(day["completion_rate"])

            # Streak badge
            s = day["streak_count"]
            badge = f"🔥{s}" if s > 0 else "—"
            ctk.CTkLabel(
                row, text=badge,
                font=ctk.CTkFont(size=12),
                width=45,
            ).grid(row=0, column=2, sticky="e")

            # Percentage
            pct = int(day["completion_rate"] * 100)
            ctk.CTkLabel(
                row, text=f"{pct}%",
                font=ctk.CTkFont(size=12),
                text_color=(
                    CLR_GREEN if day["completion_rate"] >= 0.8
                    else CLR_TEXT_DIM
                ),
                width=40,
            ).grid(row=0, column=3, sticky="e")
