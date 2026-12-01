import datetime
import os
import shutil
import tkinter as tk
from tkinter import filedialog, messagebox, ttk


def format_capacity(size_bytes):
    """Format physical capacity using a readable binary unit."""
    try:
        value = max(0, int(size_bytes or 0))
    except (TypeError, ValueError):
        return "0 bytes"

    units = ("bytes", "KB", "MB", "GB", "TB")
    amount = float(value)
    unit = units[0]
    for unit in units:
        if amount < 1024 or unit == units[-1]:
            break
        amount /= 1024
    if unit == "bytes":
        return f"{value} bytes"
    return f"{amount:.2f} {unit}"


class StorageCapacityTab:
    """Scan and persist physical capacity snapshots for catalogue storages."""

    def __init__(self, app, parent):
        self.app = app
        self.parent = parent
        self._build_ui()
        # setup_ui runs before init_db on first launch, so defer database reads.
        self.parent.after(150, self.refresh_storage_ids)

    def _build_ui(self):
        outer = ttk.Frame(self.parent, padding=12)
        outer.pack(fill="both", expand=True)

        ttk.Label(
            outer, text="Storage Capacity", font=("Segoe UI", 15, "bold")
        ).pack(anchor="w", pady=(0, 6))
        ttk.Label(
            outer,
            text=("Select a Storage ID and scan its attached media. Used and free space "
                  "are physical volume values and are saved in the active database."),
            wraplength=1100
        ).pack(anchor="w", pady=(0, 12))

        controls = ttk.LabelFrame(outer, text="Capacity scan", padding=10)
        controls.pack(fill="x", pady=(0, 10))

        row1 = ttk.Frame(controls)
        row1.pack(fill="x", pady=3)
        ttk.Label(row1, text="Storage ID:", width=16).pack(side="left")
        self.storage_id_var = tk.StringVar()
        self.storage_id_combo = ttk.Combobox(
            row1, textvariable=self.storage_id_var, state="readonly", width=28
        )
        self.storage_id_combo.pack(side="left", padx=(0, 8))
        self.storage_id_combo.bind("<<ComboboxSelected>>", self._on_storage_selected)
        ttk.Button(row1, text="Refresh", command=self.refresh_storage_ids).pack(side="left")

        row2 = ttk.Frame(controls)
        row2.pack(fill="x", pady=3)
        ttk.Label(row2, text="Media root:", width=16).pack(side="left")
        self.media_path_var = tk.StringVar()
        ttk.Entry(row2, textvariable=self.media_path_var).pack(
            side="left", fill="x", expand=True, padx=(0, 8)
        )
        ttk.Button(row2, text="Browse...", command=self._browse_media).pack(side="left")
        ttk.Button(row2, text="Scan selected media", command=self.scan_selected_media).pack(
            side="left", padx=(8, 0)
        )

        self.status_var = tk.StringVar(value="Select a Storage ID and scan its media.")
        ttk.Label(outer, textvariable=self.status_var).pack(anchor="w", pady=(0, 8))

        table_frame = ttk.LabelFrame(outer, text="Saved capacity snapshots", padding=6)
        table_frame.pack(fill="both", expand=True)
        columns = ("storage_id", "media_path", "used", "free", "total", "scanned_at")
        self.tree = ttk.Treeview(table_frame, columns=columns, show="headings")
        headings = {
            "storage_id": "Storage ID", "media_path": "Media Path", "used": "Used",
            "free": "Free", "total": "Total Capacity", "scanned_at": "Last Scanned",
        }
        widths = {
            "storage_id": 140, "media_path": 360, "used": 125,
            "free": 125, "total": 135, "scanned_at": 170,
        }
        for column in columns:
            self.tree.heading(column, text=headings[column])
            self.tree.column(column, width=widths[column], anchor="w")
        for column in ("used", "free", "total"):
            self.tree.column(column, anchor="e")
        scroll = ttk.Scrollbar(table_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        self.tree.bind("<<TreeviewSelect>>", self._on_row_selected)

    def _connect(self):
        return self.app.get_connection()

    def _browse_media(self):
        path = filedialog.askdirectory(title="Select attached storage media", parent=self.parent)
        if path:
            self.media_path_var.set(path)

    def _on_storage_selected(self, _event=None):
        storage_id = self.storage_id_var.get().strip()
        if not storage_id:
            return
        try:
            conn = self._connect()
            row = conn.execute(
                "SELECT media_path FROM StorageCapacity WHERE storage_id=?", (storage_id,)
            ).fetchone()
            if not row:
                row = conn.execute(
                    "SELECT full_path FROM Files WHERE storage_id=? "
                    "AND full_path IS NOT NULL AND TRIM(full_path) <> '' "
                    "ORDER BY id DESC LIMIT 1", (storage_id,)
                ).fetchone()
            conn.close()
            if row and row[0]:
                self.media_path_var.set(self._volume_root(row[0]))
        except Exception:
            pass

    @staticmethod
    def _volume_root(path):
        path = os.path.abspath(os.path.normpath(path))
        drive, _ = os.path.splitdrive(path)
        if drive:
            return drive + os.sep
        return path if os.path.isdir(path) else os.path.dirname(path)

    def refresh_storage_ids(self):
        try:
            conn = self._connect()
            rows = conn.execute(
                "SELECT DISTINCT storage_id FROM Files "
                "WHERE storage_id IS NOT NULL AND TRIM(storage_id) <> '' "
                "ORDER BY storage_id"
            ).fetchall()
            saved = conn.execute(
                "SELECT storage_id FROM StorageCapacity ORDER BY storage_id"
            ).fetchall()
            conn.close()
            values = sorted({row[0] for row in rows + saved if row[0]})
            self.storage_id_combo["values"] = values
            if self.storage_id_var.get() not in values and values:
                self.storage_id_var.set(values[0])
                self._on_storage_selected()
            self.refresh_saved_capacities()
        except Exception as exc:
            self.status_var.set(f"Capacity data unavailable: {exc}")

    def scan_selected_media(self):
        storage_id = self.storage_id_var.get().strip()
        media_path = self.media_path_var.get().strip()
        if not storage_id:
            messagebox.showwarning("Storage Capacity", "Select a Storage ID first.", parent=self.parent)
            return
        if not media_path or not os.path.isdir(media_path):
            messagebox.showwarning("Storage Capacity", "Select a valid media root.", parent=self.parent)
            return

        try:
            usage = shutil.disk_usage(media_path)
            used = usage.total - usage.free
            scanned_at = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
            conn = self._connect()
            conn.execute(
                "INSERT INTO StorageCapacity "
                "(storage_id, media_path, total_bytes, used_bytes, free_bytes, scanned_at) "
                "VALUES (?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(storage_id) DO UPDATE SET "
                "media_path=excluded.media_path, total_bytes=excluded.total_bytes, "
                "used_bytes=excluded.used_bytes, free_bytes=excluded.free_bytes, "
                "scanned_at=excluded.scanned_at",
                (storage_id, media_path, usage.total, used, usage.free, scanned_at),
            )
            conn.commit()
            conn.close()
            self.refresh_storage_ids()
            self.status_var.set(
                f"{storage_id}: {format_capacity(used)} used, "
                f"{format_capacity(usage.free)} free."
            )
        except OSError as exc:
            messagebox.showerror("Storage Capacity", f"Capacity scan failed:\n{exc}", parent=self.parent)
        except Exception as exc:
            messagebox.showerror("Storage Capacity", f"Could not save capacity:\n{exc}", parent=self.parent)

    def refresh_saved_capacities(self, storage_ids=None):
        """Refresh only explicitly requested Storage IDs.

        A drive letter can be reused by different media.  Re-reading every
        saved media path would therefore attribute the currently attached
        disk to stale Storage IDs.  With no IDs supplied this method only
        reloads the saved snapshots for display.
        """
        try:
            conn = self._connect()
            rows = conn.execute(
                "SELECT storage_id, media_path FROM StorageCapacity ORDER BY storage_id"
            ).fetchall()
            wanted = set(storage_ids or [])
            for storage_id, media_path in rows:
                if storage_id not in wanted:
                    continue
                if not os.path.isdir(media_path):
                    continue
                usage = shutil.disk_usage(media_path)
                conn.execute(
                    "UPDATE StorageCapacity SET total_bytes=?, used_bytes=?, "
                    "free_bytes=? WHERE storage_id=?",
                    (usage.total, usage.total - usage.free, usage.free, storage_id),
                )
            conn.commit()
            display_rows = conn.execute(
                "SELECT storage_id, media_path, used_bytes, free_bytes, "
                "total_bytes, scanned_at FROM StorageCapacity ORDER BY storage_id"
            ).fetchall()
            conn.close()
        except Exception as exc:
            self.status_var.set(f"Capacity refresh failed: {exc}")
            return

        self.tree.delete(*self.tree.get_children())
        for row in display_rows:
            self.tree.insert(
                "", "end",
                values=(
                    row[0], row[1], format_capacity(row[2]), format_capacity(row[3]),
                    format_capacity(row[4]), row[5],
                ),
            )

    def _on_row_selected(self, _event=None):
        selected = self.tree.selection()
        if selected:
            values = self.tree.item(selected[0], "values")
            self.storage_id_var.set(values[0])
            self.media_path_var.set(values[1])
