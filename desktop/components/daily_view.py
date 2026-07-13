"""
desktop/components/daily_view.py — Daily View Tab

Shows all active tasks for a selected date with toggle switches
to mark each task as Done / Not Done. Changes are saved to
daily_log in real-time. Includes a date picker and a manual
streak recalculation button.
"""

import logging
from datetime import date, timedelta
from tkinter import messagebox

import customtkinter as ctk

from database.connection import DatabaseManager, DatabaseError
from desktop.utils.helpers import (
    format_date,
    get_daily_log,
    update_task_status,
    calculate_daily_stats,
)

logger = logging.getLogger("desktop.daily_view")

# ── Colors ─────────────────────────────────────────────────────
CLR_BG_CARD    = ("#F0F0F0", "#1E1E2E")
CLR_ACCENT     = ("#3B82F6", "#60A5FA")
CLR_GREEN      = ("#22C55E", "#4ADE80")
CLR_RED        = ("#EF4444", "#F87171")
CLR_TEXT_DIM   = ("#6B7280", "#9CA3AF")
CLR_DONE_BG    = ("#DCFCE7", "#14532D")
CLR_NOTDONE_BG = ("#FEE2E2", "#7F1D1D")


class DailyViewTab(ctk.CTkFrame):
    """
    View and toggle task completion for any date.
    """

    def __init__(self, master, db: DatabaseManager, on_data_changed=None, **kwargs):
        super().__init__(master, fg_color="transparent", **kwargs)
        self.db = db
        self.on_data_changed = on_data_changed  # callback to refresh dashboard
        self._selected_date = date.today()
        self._build_ui()
        self.refresh()

    # ══════════════════════════════════════════════════════════
    # UI Construction
    # ══════════════════════════════════════════════════════════

    def _build_ui(self) -> None:
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        # ── Row 0: Header ────────────────────────────────────
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=20, pady=(20, 5))
        header.grid_columnconfigure(2, weight=1)

        ctk.CTkLabel(
            header, text="📋  Daily View",
            font=ctk.CTkFont(size=24, weight="bold"),
        ).grid(row=0, column=0, sticky="w")

        # ── Row 1: Date Navigation ───────────────────────────
        nav = ctk.CTkFrame(self, fg_color=CLR_BG_CARD, corner_radius=12)
        nav.grid(row=1, column=0, sticky="ew", padx=20, pady=(5, 10))
        nav.grid_columnconfigure(2, weight=1)

        btn_prev = ctk.CTkButton(
            nav, text="◀  Prev", width=100,
            fg_color=CLR_ACCENT,
            hover_color=("#2563EB", "#3B82F6"),
            command=self._go_prev_day,
        )
        btn_prev.grid(row=0, column=0, padx=10, pady=10)

        self.lbl_current_date = ctk.CTkLabel(
            nav, text="",
            font=ctk.CTkFont(size=16, weight="bold"),
        )
        self.lbl_current_date.grid(row=0, column=1, padx=10)

        btn_today = ctk.CTkButton(
            nav, text="Today", width=80,
            fg_color=CLR_GREEN,
            hover_color=("#16A34A", "#22C55E"),
            command=self._go_today,
        )
        btn_today.grid(row=0, column=2)

        btn_next = ctk.CTkButton(
            nav, text="Next  ▶", width=100,
            fg_color=CLR_ACCENT,
            hover_color=("#2563EB", "#3B82F6"),
            command=self._go_next_day,
        )
        btn_next.grid(row=0, column=3, padx=10, pady=10)

        # Recalculate Streak button
        btn_recalc = ctk.CTkButton(
            nav, text="🔄  Recalculate Streak", width=170,
            fg_color=("#F97316", "#FB923C"),
            hover_color=("#EA580C", "#F97316"),
            command=self._recalculate_streak,
        )
        btn_recalc.grid(row=0, column=4, padx=(20, 10), pady=10)

        # ── Row 2: Task List ─────────────────────────────────
        self.task_list_frame = ctk.CTkScrollableFrame(
            self, fg_color=CLR_BG_CARD, corner_radius=16,
        )
        self.task_list_frame.grid(
            row=2, column=0, sticky="nsew", padx=20, pady=(0, 10)
        )
        self.task_list_frame.grid_columnconfigure(1, weight=1)

        # ── Row 3: Summary Bar ───────────────────────────────
        self.summary_frame = ctk.CTkFrame(
            self, fg_color=CLR_BG_CARD, corner_radius=12, height=50,
        )
        self.summary_frame.grid(
            row=3, column=0, sticky="ew", padx=20, pady=(0, 20)
        )
        self.summary_frame.grid_columnconfigure(1, weight=1)

        self.lbl_summary = ctk.CTkLabel(
            self.summary_frame, text="",
            font=ctk.CTkFont(size=14, weight="bold"),
        )
        self.lbl_summary.grid(row=0, column=0, padx=15, pady=12, sticky="w")

        self.lbl_streak_info = ctk.CTkLabel(
            self.summary_frame, text="",
            font=ctk.CTkFont(size=14),
            text_color=CLR_TEXT_DIM,
        )
        self.lbl_streak_info.grid(row=0, column=1, padx=15, pady=12, sticky="e")

    # ══════════════════════════════════════════════════════════
    # Date Navigation
    # ══════════════════════════════════════════════════════════

    def _go_prev_day(self) -> None:
        self._selected_date -= timedelta(days=1)
        self.refresh()

    def _go_next_day(self) -> None:
        self._selected_date += timedelta(days=1)
        self.refresh()

    def _go_today(self) -> None:
        self._selected_date = date.today()
        self.refresh()

    # ══════════════════════════════════════════════════════════
    # Refresh / Render
    # ══════════════════════════════════════════════════════════

    def refresh(self) -> None:
        """Reload daily log data and re-render the task list."""
        try:
            self._render()
        except DatabaseError as exc:
            logger.error("Daily view refresh failed: %s", exc)
            messagebox.showerror("Database Error", str(exc))

    def _render(self) -> None:
        """Build the task list for the selected date."""
        # Update date label
        is_today = self._selected_date == date.today()
        date_str = format_date(self._selected_date)
        if is_today:
            date_str += "  (Today)"
        self.lbl_current_date.configure(text=date_str)

        # Clear existing task widgets
        for widget in self.task_list_frame.winfo_children():
            widget.destroy()

        # Fetch log
        log_entries = get_daily_log(self.db, self._selected_date)

        if not log_entries:
            ctk.CTkLabel(
                self.task_list_frame,
                text="No active tasks found. Add tasks in the 'Manage Tasks' tab.",
                font=ctk.CTkFont(size=14),
                text_color=CLR_TEXT_DIM,
            ).grid(row=0, column=0, columnspan=3, pady=40)
            self._update_summary(0, 0)
            return

        # Group by category
        current_category = None
        row_idx = 0

        for entry in log_entries:
            # Category header
            if entry["category"] != current_category:
                current_category = entry["category"]
                cat_label = ctk.CTkLabel(
                    self.task_list_frame,
                    text=f"  📂  {current_category}",
                    font=ctk.CTkFont(size=13, weight="bold"),
                    text_color=CLR_ACCENT,
                    anchor="w",
                )
                cat_label.grid(
                    row=row_idx, column=0, columnspan=3,
                    sticky="ew", padx=5, pady=(15 if row_idx > 0 else 10, 5),
                )
                row_idx += 1

            # Task Row
            task_row = self._create_task_row(
                self.task_list_frame, entry, row_idx
            )
            row_idx += 1

        # Update summary
        done = sum(1 for e in log_entries if e["status"])
        total = len(log_entries)
        self._update_summary(done, total)

    def _create_task_row(
        self, parent, entry: dict, row_idx: int
    ) -> ctk.CTkFrame:
        """
        Create a single task row with status indicator and toggle switch.

        Args:
            parent: Parent frame.
            entry: Dict with task info (task_id, task_name, status, etc.)
            row_idx: Grid row index.

        Returns:
            The row frame.
        """
        is_done = entry["status"]

        # Row container
        row_bg = CLR_DONE_BG if is_done else CLR_NOTDONE_BG
        row_frame = ctk.CTkFrame(
            parent, fg_color=row_bg, corner_radius=10, height=50,
        )
        row_frame.grid(
            row=row_idx, column=0, columnspan=3,
            sticky="ew", padx=10, pady=3,
        )
        row_frame.grid_columnconfigure(1, weight=1)

        # Status icon
        icon = "✅" if is_done else "⬜"
        ctk.CTkLabel(
            row_frame, text=icon,
            font=ctk.CTkFont(size=20),
            width=40,
        ).grid(row=0, column=0, padx=(12, 5), pady=10)

        # Task name
        ctk.CTkLabel(
            row_frame,
            text=entry["task_name"],
            font=ctk.CTkFont(size=15, weight="bold" if is_done else "normal"),
            anchor="w",
        ).grid(row=0, column=1, sticky="ew", padx=5, pady=10)

        # Toggle switch
        switch_var = ctk.BooleanVar(value=is_done)

        def on_toggle(task_id=entry["task_id"], var=switch_var):
            new_val = var.get()
            try:
                update_task_status(
                    self.db, self._selected_date, task_id, new_val
                )
                self.refresh()
                # Notify dashboard to refresh
                if self.on_data_changed:
                    self.on_data_changed()
            except DatabaseError as exc:
                logger.error("Failed to update task status: %s", exc)
                messagebox.showerror("Error", str(exc))
                var.set(not new_val)  # revert

        switch = ctk.CTkSwitch(
            row_frame, text="",
            variable=switch_var,
            command=on_toggle,
            onvalue=True, offvalue=False,
            progress_color=CLR_GREEN,
            width=50,
        )
        switch.grid(row=0, column=2, padx=(5, 15), pady=10)

        return row_frame

    # ══════════════════════════════════════════════════════════
    # Summary Bar
    # ══════════════════════════════════════════════════════════

    def _update_summary(self, done: int, total: int) -> None:
        """Update the bottom summary bar."""
        if total == 0:
            self.lbl_summary.configure(text="No tasks to track.")
            self.lbl_streak_info.configure(text="")
            return

        rate = done / total
        pct = int(rate * 100)
        color = CLR_GREEN if rate >= 0.8 else CLR_RED
        threshold_note = "✅ Streak maintained!" if rate >= 0.8 else "⚠️ Below 80% threshold"

        self.lbl_summary.configure(
            text=f"Completed: {done}/{total}  ({pct}%)",
            text_color=color,
        )
        self.lbl_streak_info.configure(text=threshold_note)

    # ══════════════════════════════════════════════════════════
    # Streak Recalculation
    # ══════════════════════════════════════════════════════════

    def _recalculate_streak(self) -> None:
        """
        Recalculate streak_data for the selected date.
        Useful if tasks were toggled after the bot already ran.
        """
        try:
            stats = calculate_daily_stats(self.db, self._selected_date)
            streak = stats["streak_count"]
            pct = int(stats["completion_rate"] * 100)

            messagebox.showinfo(
                "Streak Recalculated",
                f"Date: {format_date(self._selected_date)}\n"
                f"Completion: {stats['total_completed']}/{stats['total_tasks']} ({pct}%)\n"
                f"Current Streak: {streak} day{'s' if streak != 1 else ''}"
                f" {'🔥' if streak > 0 else ''}",
            )

            self.refresh()
            if self.on_data_changed:
                self.on_data_changed()

        except DatabaseError as exc:
            messagebox.showerror("Error", f"Recalculation failed:\n{exc}")
