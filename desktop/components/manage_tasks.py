"""
desktop/components/manage_tasks.py — Manage Tasks Tab

Provides a full CRUD interface for study/habit tasks:
  - View all tasks (active + inactive) in a scrollable list
  - Add new tasks with custom name + category
  - Edit existing task names and categories
  - Soft-delete (deactivate) tasks
  - Re-activate previously deactivated tasks
  - Add custom categories on the fly
"""

import logging
from tkinter import messagebox

import customtkinter as ctk

from database.connection import DatabaseManager, DatabaseError
from desktop.utils.helpers import get_all_tasks, get_all_categories

logger = logging.getLogger("desktop.manage_tasks")

# ── Colors ─────────────────────────────────────────────────────
CLR_BG_CARD    = ("#F0F0F0", "#1E1E2E")
CLR_ACCENT     = ("#3B82F6", "#60A5FA")
CLR_GREEN      = ("#22C55E", "#4ADE80")
CLR_RED        = ("#EF4444", "#F87171")
CLR_YELLOW     = ("#EAB308", "#FACC15")
CLR_TEXT_DIM   = ("#6B7280", "#9CA3AF")
CLR_ROW_EVEN   = ("#FFFFFF", "#252538")
CLR_ROW_ODD    = ("#F8F8FC", "#1E1E2E")
CLR_INACTIVE   = ("#D1D5DB", "#4B5563")


class ManageTasksTab(ctk.CTkFrame):
    """
    CRUD interface for managing study tasks and categories.
    """

    def __init__(self, master, db: DatabaseManager, **kwargs):
        super().__init__(master, fg_color="transparent", **kwargs)
        self.db = db
        self._build_ui()
        self.refresh()

    # ══════════════════════════════════════════════════════════
    # UI Construction
    # ══════════════════════════════════════════════════════════

    def _build_ui(self) -> None:
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        # ── Header ───────────────────────────────────────────
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=20, pady=(20, 10))
        header.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            header, text="📝  Manage Tasks",
            font=ctk.CTkFont(size=24, weight="bold"),
        ).grid(row=0, column=0, sticky="w")

        btn_add = ctk.CTkButton(
            header, text="＋  Add Task", width=130,
            fg_color=CLR_GREEN, hover_color=("#16A34A", "#22C55E"),
            command=self._open_add_dialog,
        )
        btn_add.grid(row=0, column=1, sticky="e")

        # ── Task List (scrollable) ───────────────────────────
        self.list_frame = ctk.CTkScrollableFrame(
            self, fg_color=CLR_BG_CARD, corner_radius=16,
        )
        self.list_frame.grid(
            row=1, column=0, sticky="nsew", padx=20, pady=(0, 20)
        )
        self.list_frame.grid_columnconfigure(1, weight=1)

    # ══════════════════════════════════════════════════════════
    # Refresh / Render
    # ══════════════════════════════════════════════════════════

    def refresh(self) -> None:
        """Reload the task list from the database."""
        try:
            self._render_tasks()
        except DatabaseError as exc:
            logger.error("Failed to refresh tasks: %s", exc)
            messagebox.showerror("Database Error", str(exc))

    def _render_tasks(self) -> None:
        """Query tasks and rebuild the list widgets."""
        # Clear existing
        for widget in self.list_frame.winfo_children():
            widget.destroy()

        tasks = get_all_tasks(self.db)
        if not tasks:
            ctk.CTkLabel(
                self.list_frame,
                text="No tasks yet. Click '＋ Add Task' to create one.",
                font=ctk.CTkFont(size=14),
                text_color=CLR_TEXT_DIM,
            ).grid(row=0, column=0, columnspan=5, pady=30)
            return

        # Column Headers
        headers = ["#", "Task Name", "Category", "Status", "Actions"]
        weights = [0, 1, 0, 0, 0]
        widths  = [40, None, 120, 80, 180]

        for col, (h, w) in enumerate(zip(headers, widths)):
            lbl = ctk.CTkLabel(
                self.list_frame, text=h,
                font=ctk.CTkFont(size=12, weight="bold"),
                text_color=CLR_TEXT_DIM,
                width=w if w else 0,
                anchor="w",
            )
            lbl.grid(row=0, column=col, sticky="ew", padx=8, pady=(10, 5))

        self.list_frame.grid_columnconfigure(1, weight=1)

        # Task Rows
        for idx, task in enumerate(tasks, start=1):
            row_num = idx  # row 0 is headers
            bg = CLR_ROW_EVEN if idx % 2 == 0 else CLR_ROW_ODD
            is_active = task["is_active"]

            # Row Number
            ctk.CTkLabel(
                self.list_frame, text=str(idx),
                font=ctk.CTkFont(size=13),
                text_color=CLR_TEXT_DIM if is_active else CLR_INACTIVE,
                width=40, anchor="w",
            ).grid(row=row_num, column=0, sticky="w", padx=8, pady=4)

            # Task Name
            name_color = None if is_active else CLR_INACTIVE
            ctk.CTkLabel(
                self.list_frame,
                text=task["task_name"],
                font=ctk.CTkFont(
                    size=14,
                    weight="bold" if is_active else "normal",
                ),
                text_color=name_color,
                anchor="w",
            ).grid(row=row_num, column=1, sticky="ew", padx=8, pady=4)

            # Category
            ctk.CTkLabel(
                self.list_frame,
                text=task["category"],
                font=ctk.CTkFont(size=13),
                text_color=CLR_ACCENT if is_active else CLR_INACTIVE,
                width=120, anchor="w",
            ).grid(row=row_num, column=2, sticky="w", padx=8, pady=4)

            # Status Badge
            status_text = "Active" if is_active else "Inactive"
            status_color = CLR_GREEN if is_active else CLR_RED
            ctk.CTkLabel(
                self.list_frame,
                text=status_text,
                font=ctk.CTkFont(size=12, weight="bold"),
                text_color=status_color,
                width=80,
            ).grid(row=row_num, column=3, sticky="w", padx=8, pady=4)

            # Action Buttons
            action_frame = ctk.CTkFrame(
                self.list_frame, fg_color="transparent"
            )
            action_frame.grid(row=row_num, column=4, sticky="e", padx=8, pady=4)

            # Edit
            ctk.CTkButton(
                action_frame, text="✏️", width=40, height=30,
                fg_color=CLR_ACCENT,
                hover_color=("#2563EB", "#3B82F6"),
                command=lambda t=task: self._open_edit_dialog(t),
            ).pack(side="left", padx=2)

            # Toggle Active
            toggle_text = "🚫" if is_active else "✅"
            toggle_color = CLR_YELLOW if is_active else CLR_GREEN
            ctk.CTkButton(
                action_frame, text=toggle_text, width=40, height=30,
                fg_color=toggle_color,
                hover_color=("#CA8A04", "#EAB308") if is_active
                    else ("#16A34A", "#22C55E"),
                command=lambda t=task: self._toggle_active(t),
            ).pack(side="left", padx=2)

            # Delete (permanent)
            ctk.CTkButton(
                action_frame, text="🗑️", width=40, height=30,
                fg_color=CLR_RED,
                hover_color=("#DC2626", "#EF4444"),
                command=lambda t=task: self._delete_task(t),
            ).pack(side="left", padx=2)

    # ══════════════════════════════════════════════════════════
    # Add Task Dialog
    # ══════════════════════════════════════════════════════════

    def _open_add_dialog(self) -> None:
        """Open a modal dialog to create a new task."""
        dialog = ctk.CTkToplevel(self)
        dialog.title("Add New Task")
        dialog.geometry("420x320")
        dialog.resizable(False, False)
        dialog.transient(self.winfo_toplevel())
        dialog.grab_set()

        # Center dialog
        dialog.update_idletasks()
        x = self.winfo_toplevel().winfo_x() + 200
        y = self.winfo_toplevel().winfo_y() + 150
        dialog.geometry(f"+{x}+{y}")

        ctk.CTkLabel(
            dialog, text="Create New Task",
            font=ctk.CTkFont(size=18, weight="bold"),
        ).pack(pady=(20, 15))

        # Task Name
        ctk.CTkLabel(dialog, text="Task Name:").pack(padx=30, anchor="w")
        entry_name = ctk.CTkEntry(dialog, width=360, placeholder_text="e.g. Grammar Practice")
        entry_name.pack(padx=30, pady=(2, 10))

        # Category
        ctk.CTkLabel(dialog, text="Category:").pack(padx=30, anchor="w")

        categories = get_all_categories(self.db)
        if not categories:
            categories = ["German", "Data Science"]

        combo_category = ctk.CTkComboBox(
            dialog, width=360, values=categories,
            state="normal",  # allows typing custom categories
        )
        combo_category.pack(padx=30, pady=(2, 5))
        combo_category.set(categories[0] if categories else "")

        ctk.CTkLabel(
            dialog,
            text="💡 Type a new category name to create it.",
            font=ctk.CTkFont(size=11),
            text_color=CLR_TEXT_DIM,
        ).pack(padx=30, anchor="w")

        # Buttons
        btn_frame = ctk.CTkFrame(dialog, fg_color="transparent")
        btn_frame.pack(pady=20)

        def on_save():
            name = entry_name.get().strip()
            category = combo_category.get().strip()
            if not name:
                messagebox.showwarning("Validation", "Task name cannot be empty.")
                return
            if not category:
                messagebox.showwarning("Validation", "Category cannot be empty.")
                return
            try:
                self._insert_task(name, category)
                dialog.destroy()
                self.refresh()
            except DatabaseError as exc:
                messagebox.showerror("Database Error", str(exc))

        ctk.CTkButton(
            btn_frame, text="Save", width=120,
            fg_color=CLR_GREEN, hover_color=("#16A34A", "#22C55E"),
            command=on_save,
        ).pack(side="left", padx=10)

        ctk.CTkButton(
            btn_frame, text="Cancel", width=120,
            fg_color=CLR_RED, hover_color=("#DC2626", "#EF4444"),
            command=dialog.destroy,
        ).pack(side="left", padx=10)

    # ══════════════════════════════════════════════════════════
    # Edit Task Dialog
    # ══════════════════════════════════════════════════════════

    def _open_edit_dialog(self, task: dict) -> None:
        """Open a modal dialog to edit an existing task."""
        dialog = ctk.CTkToplevel(self)
        dialog.title("Edit Task")
        dialog.geometry("420x320")
        dialog.resizable(False, False)
        dialog.transient(self.winfo_toplevel())
        dialog.grab_set()

        dialog.update_idletasks()
        x = self.winfo_toplevel().winfo_x() + 200
        y = self.winfo_toplevel().winfo_y() + 150
        dialog.geometry(f"+{x}+{y}")

        ctk.CTkLabel(
            dialog, text="Edit Task",
            font=ctk.CTkFont(size=18, weight="bold"),
        ).pack(pady=(20, 15))

        # Task Name
        ctk.CTkLabel(dialog, text="Task Name:").pack(padx=30, anchor="w")
        entry_name = ctk.CTkEntry(dialog, width=360)
        entry_name.pack(padx=30, pady=(2, 10))
        entry_name.insert(0, task["task_name"])

        # Category
        ctk.CTkLabel(dialog, text="Category:").pack(padx=30, anchor="w")

        categories = get_all_categories(self.db)
        if not categories:
            categories = ["German", "Data Science"]

        combo_category = ctk.CTkComboBox(
            dialog, width=360, values=categories,
            state="normal",
        )
        combo_category.pack(padx=30, pady=(2, 5))
        combo_category.set(task["category"])

        ctk.CTkLabel(
            dialog,
            text="💡 Type a new category name to create it.",
            font=ctk.CTkFont(size=11),
            text_color=CLR_TEXT_DIM,
        ).pack(padx=30, anchor="w")

        # Buttons
        btn_frame = ctk.CTkFrame(dialog, fg_color="transparent")
        btn_frame.pack(pady=20)

        def on_save():
            name = entry_name.get().strip()
            category = combo_category.get().strip()
            if not name:
                messagebox.showwarning("Validation", "Task name cannot be empty.")
                return
            if not category:
                messagebox.showwarning("Validation", "Category cannot be empty.")
                return
            try:
                self._update_task(task["task_id"], name, category)
                dialog.destroy()
                self.refresh()
            except DatabaseError as exc:
                messagebox.showerror("Database Error", str(exc))

        ctk.CTkButton(
            btn_frame, text="Save Changes", width=140,
            fg_color=CLR_GREEN, hover_color=("#16A34A", "#22C55E"),
            command=on_save,
        ).pack(side="left", padx=10)

        ctk.CTkButton(
            btn_frame, text="Cancel", width=120,
            fg_color=CLR_RED, hover_color=("#DC2626", "#EF4444"),
            command=dialog.destroy,
        ).pack(side="left", padx=10)

    # ══════════════════════════════════════════════════════════
    # Database Operations
    # ══════════════════════════════════════════════════════════

    def _insert_task(self, name: str, category: str) -> None:
        """Insert a new task into tasks_list."""
        with self.db.transaction() as cur:
            cur.execute(
                "INSERT INTO tasks_list (task_name, category) VALUES (%s, %s)",
                (name, category),
            )
        logger.info("Task added: '%s' [%s]", name, category)

    def _update_task(self, task_id: int, name: str, category: str) -> None:
        """Update an existing task's name and category."""
        with self.db.transaction() as cur:
            cur.execute(
                "UPDATE tasks_list SET task_name = %s, category = %s "
                "WHERE task_id = %s",
                (name, category, task_id),
            )
        logger.info("Task #%d updated: '%s' [%s]", task_id, name, category)

    def _toggle_active(self, task: dict) -> None:
        """Toggle the is_active flag for a task."""
        new_status = not task["is_active"]
        action = "activated" if new_status else "deactivated"

        with self.db.transaction() as cur:
            cur.execute(
                "UPDATE tasks_list SET is_active = %s WHERE task_id = %s",
                (new_status, task["task_id"]),
            )

        logger.info("Task #%d %s.", task["task_id"], action)
        self.refresh()

    def _delete_task(self, task: dict) -> None:
        """Permanently delete a task (with confirmation)."""
        confirmed = messagebox.askyesno(
            "Confirm Deletion",
            f"Permanently delete '{task['task_name']}'?\n\n"
            f"This will also remove all related daily log entries.\n"
            f"This action cannot be undone.",
        )
        if not confirmed:
            return

        try:
            with self.db.transaction() as cur:
                cur.execute(
                    "DELETE FROM tasks_list WHERE task_id = %s",
                    (task["task_id"],),
                )
            logger.info("Task #%d deleted permanently.", task["task_id"])
            self.refresh()
        except DatabaseError as exc:
            messagebox.showerror("Database Error", str(exc))
