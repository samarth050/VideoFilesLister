import csv
import os
import queue
import threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

from recovery.recovery_manager import RecoveryManager


class RecoveryTab:
    """Storage recovery UI, including reviewed transactional reconciliation."""

    def __init__(self, app, parent):
        self.app = app
        self.parent = parent
        self.queue = queue.Queue()
        self.cancel_event = threading.Event()
        self.worker = None
        self.matches = []
        self.inventory = []
        self.batch_id = None
        self.history_ids = {}
        self.use_hash_var = tk.BooleanVar(value=False)
        self._build_ui()
        self.refresh_storage_ids()
        self.parent.after(150, self._poll_queue)

    def _build_ui(self):
        outer = ttk.Frame(self.parent, padding=12)
        outer.pack(fill="both", expand=True)

        ttk.Label(
            outer, text="Storage Recovery & Reconciliation",
            font=("Segoe UI", 15, "bold")
        ).pack(anchor="w", pady=(0, 10))

        ttk.Label(
            outer,
            text=("Scan recovered files, review proposed matches, then approve individual "
                  "matches before applying them transactionally to Files."),
            wraplength=1100
        ).pack(anchor="w", pady=(0, 12))

        source = ttk.LabelFrame(outer, text="Recovery source", padding=10)
        source.pack(fill="x", pady=(0, 10))

        row1 = ttk.Frame(source)
        row1.pack(fill="x", pady=3)
        ttk.Label(row1, text="Damaged Storage ID:", width=22).pack(side="left")
        self.old_storage_var = tk.StringVar()
        self.old_storage_combo = ttk.Combobox(
            row1, textvariable=self.old_storage_var, state="readonly", width=28
        )
        self.old_storage_combo.pack(side="left", padx=(0, 20))
        ttk.Button(row1, text="Refresh Storage IDs",
                   command=self.refresh_storage_ids).pack(side="left")

        row2 = ttk.Frame(source)
        row2.pack(fill="x", pady=5)
        ttk.Label(row2, text="New storage ID:", width=22).pack(side="left")
        self.new_storage_var = tk.StringVar()
        self.new_storage_combo = ttk.Combobox(
            row2, textvariable=self.new_storage_var, state="normal", width=28
        )
        self.new_storage_combo.pack(side="left", padx=(0, 20))
        ttk.Label(row2, text="(Storage ID written to approved Files records)").pack(side="left")

        row3 = ttk.Frame(source)
        row3.pack(fill="x", pady=5)
        ttk.Label(row3, text="Recovered files folder:", width=22).pack(side="left")
        self.root_var = tk.StringVar()
        ttk.Entry(row3, textvariable=self.root_var).pack(side="left", fill="x", expand=True, padx=(0, 8))
        ttk.Button(row3, text="Browse...", command=self.browse_root).pack(side="left")

        actions = ttk.Frame(outer)
        actions.pack(fill="x", pady=(0, 8))
        self.scan_button = ttk.Button(actions, text="Scan & Match", command=self.start_scan)
        self.scan_button.pack(side="left")
        self.cancel_button = ttk.Button(actions, text="Cancel", command=self.cancel_scan, state="disabled")
        self.cancel_button.pack(side="left", padx=6)
        ttk.Checkbutton(
            actions, text="Use SHA-256 hash checking (slower)",
            variable=self.use_hash_var
        ).pack(side="left", padx=12)
        ttk.Button(actions, text="Export Results CSV", command=self.export_csv).pack(side="left", padx=6)
        ttk.Button(actions, text="Approve selected", command=self.approve_selected).pack(side="left", padx=6)
        ttk.Button(actions, text="Reject selected", command=self.reject_selected).pack(side="left")
        ttk.Button(actions, text="Apply approved", command=self.apply_approved).pack(side="left", padx=6)
        ttk.Button(actions, text="Rollback batch", command=self.rollback_batch).pack(side="left")
        ttk.Button(actions, text="Verify DB vs disk", command=self.verify_batch).pack(side="left", padx=6)

        self.progress = ttk.Progressbar(outer, mode="determinate", maximum=100)
        self.progress.pack(fill="x", pady=4)
        self.status_var = tk.StringVar(value="Ready. Select the damaged Storage ID and recovered folder.")
        ttk.Label(outer, textvariable=self.status_var).pack(anchor="w", pady=(2, 8))

        summary = ttk.Frame(outer)
        summary.pack(fill="x", pady=(0, 8))
        self.summary_vars = {}
        for key, label in [
            ("scanned", "Files scanned"), ("hashes", "Hashes calculated"),
            ("matched", "Matched candidates"), ("review", "Need review"),
            ("unmatched", "Unmatched")
        ]:
            box = ttk.LabelFrame(summary, text=label, padding=6)
            box.pack(side="left", fill="x", expand=True, padx=(0, 6))
            var = tk.StringVar(value="0")
            self.summary_vars[key] = var
            ttk.Label(box, textvariable=var, font=("Segoe UI", 13, "bold")).pack()

        result_frame = ttk.LabelFrame(outer, text="Proposed matches (read-only)", padding=6)
        result_frame.pack(fill="both", expand=True)
        columns = ("status", "recovered", "database", "method", "confidence", "notes")
        self.tree = ttk.Treeview(
            result_frame, columns=columns, show="headings", height=14,
            selectmode="extended"
        )
        headings = {
            "status": "Status", "recovered": "Recovered file",
            "database": "Existing database record", "method": "Match method",
            "confidence": "Confidence", "notes": "Notes"
        }
        widths = {"status": 135, "recovered": 250, "database": 250,
                  "method": 150, "confidence": 90, "notes": 330}
        for col in columns:
            self.tree.heading(col, text=headings[col])
            self.tree.column(col, width=widths[col], anchor="w")
        self.tree.tag_configure("applied", foreground="#666666")
        yscroll = ttk.Scrollbar(result_frame, orient="vertical", command=self.tree.yview)
        xscroll = ttk.Scrollbar(result_frame, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=yscroll.set, xscrollcommand=xscroll.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        yscroll.grid(row=0, column=1, sticky="ns")
        xscroll.grid(row=1, column=0, sticky="ew")
        result_frame.rowconfigure(0, weight=1)
        result_frame.columnconfigure(0, weight=1)

    def refresh_storage_ids(self):
        try:
            db = self.app.current_db_path
            if not db or not os.path.exists(db):
                values = []
            else:
                from recovery.recovery_database import RecoveryDatabase
                values = RecoveryDatabase(db).get_storage_ids()
            self.old_storage_combo["values"] = values
            self.new_storage_combo["values"] = values
            if self.old_storage_var.get() not in values and values:
                self.old_storage_var.set(values[0])
        except Exception as exc:
            messagebox.showerror("Recovery", f"Could not load Storage IDs:\n{exc}", parent=self.parent)

    def browse_root(self):
        path = filedialog.askdirectory(title="Select recovered files folder", parent=self.parent)
        if path:
            self.root_var.set(path)

    def start_scan(self):
        db_path = self.app.current_db_path
        old_sid = self.old_storage_var.get().strip()
        root = self.root_var.get().strip()
        if not db_path or not os.path.isfile(db_path):
            messagebox.showwarning("Recovery", "Open a valid VideoFiles database first.", parent=self.parent)
            return
        if not old_sid:
            messagebox.showwarning("Recovery", "Select the damaged Storage ID.", parent=self.parent)
            return
        if not root or not os.path.isdir(root):
            messagebox.showwarning("Recovery", "Select a valid recovered-files folder.", parent=self.parent)
            return
        if not self.new_storage_var.get().strip():
            messagebox.showwarning("Recovery", "Enter a label for the new storage device.", parent=self.parent)
            return

        self._clear_results()
        self.cancel_event.clear()
        self.scan_button.configure(state="disabled")
        self.cancel_button.configure(state="normal")
        self.status_var.set("Scanning recovered files...")
        self.progress.configure(value=0, maximum=100)
        self.worker = threading.Thread(
            target=self._worker_run,
            args=(db_path, old_sid, self.new_storage_var.get().strip(), root, self.use_hash_var.get()),
            daemon=True
        )
        self.worker.start()

    def _worker_run(self, db_path, old_sid, new_sid, root, use_hash=False):
        try:
            manager = RecoveryManager(db_path)
            inventory, matches = manager.run_inventory_and_match(
                old_sid, root,
                progress_callback=lambda *args: self.queue.put(("progress", args)),
                cancel_event=self.cancel_event,
                use_hash=use_hash,
                new_storage_id=new_sid
            )
            self.queue.put(("complete", (
                inventory, matches, self.cancel_event.is_set(), manager.already_present_count
            )))
        except Exception as exc:
            self.queue.put(("error", str(exc)))

    def cancel_scan(self):
        self.cancel_event.set()
        self.status_var.set("Cancellation requested; current file operation will finish first.")

    def _poll_queue(self):
        try:
            while True:
                kind, payload = self.queue.get_nowait()
                if kind == "progress":
                    args = payload
                    if args and args[0] == "scan":
                        self.status_var.set(f"Scanning: {args[2]}")
                        self.summary_vars["scanned"].set(str(args[1]))
                    elif args and args[0] == "hash":
                        _, current, total, filename = args
                        self.progress.configure(maximum=max(total, 1), value=current)
                        self.status_var.set(f"Hashing {current}/{total}: {filename}")
                        self.summary_vars["hashes"].set(str(current))
                    elif args and args[0] == "scan_error":
                        self.status_var.set(f"Skipped unreadable file: {args[1]}")
                elif kind == "complete":
                    self.inventory, self.matches, cancelled, already_present = payload
                    self._display_results(already_present)
                    self.scan_button.configure(state="normal")
                    self.cancel_button.configure(state="disabled")
                    if cancelled:
                        self.status_var.set("Cancelled; partial results shown.")
                    elif already_present and already_present == len(self.inventory):
                        messagebox.showinfo(
                            "Recovery",
                            "All files/records in the recovered folder are already part "
                            "of the new Storage ID for this session.",
                            parent=self.parent,
                        )
                        self.status_var.set(
                            "All recovered files are already part of the new Storage ID."
                        )
                    elif already_present:
                        self.status_var.set(
                            f"Scan completed. Skipped {already_present} file(s) already "
                            "part of the new Storage ID."
                        )
                    else:
                        self.status_var.set(
                            "Scan and matching completed. No main database records were changed."
                        )
                elif kind == "error":
                    self.scan_button.configure(state="normal")
                    self.cancel_button.configure(state="disabled")
                    messagebox.showerror("Recovery error", payload, parent=self.parent)
                    self.status_var.set("Recovery operation failed.")
        except queue.Empty:
            pass
        self.parent.after(150, self._poll_queue)

    def _display_results(self, already_present=0):
        self.batch_id = None
        self.history_ids = {}
        if self.matches:
            try:
                from recovery.recovery_database import RecoveryDatabase
                self.batch_id = RecoveryDatabase(self.app.current_db_path).create_batch(
                    self.old_storage_var.get().strip(), self.new_storage_var.get().strip(),
                    self.root_var.get().strip(), self.matches)
                history = RecoveryDatabase(self.app.current_db_path).get_batch_matches(self.batch_id)
                self.history_ids = {row["file_id"]: row["id"] for row in history}
            except Exception as exc:
                messagebox.showerror("Recovery", f"Could not create recovery batch:\n{exc}", parent=self.parent)
                return
        for index, item in enumerate(self.matches):
            db_label = f"{item.db_filename} [ID {item.file_id}]" if item.file_id else ""
            iid = self.tree.insert("", "end", values=(
                item.status, item.recovered.filename, db_label,
                item.method, f"{item.confidence:.0%}", item.notes
            ))
            self.tree.item(iid, tags=(str(index),))
        statuses = [m.status for m in self.matches]
        self.summary_vars["scanned"].set(str(len(self.inventory)))
        self.summary_vars["hashes"].set(str(sum(bool(x.sha256) for x in self.inventory)))
        self.summary_vars["matched"].set(str(sum(s == "HASH_MATCH" for s in statuses)))
        self.summary_vars["review"].set(str(sum(s in ("REVIEW_REQUIRED", "MANUAL_REVIEW") for s in statuses)))
        self.summary_vars["unmatched"].set(str(sum(s == "UNMATCHED" for s in statuses)))
        self.progress.configure(maximum=max(len(self.inventory), 1), value=len(self.inventory))

    def _selected_history_ids(self):
        selected = self.tree.selection()
        if not selected:
            messagebox.showinfo("Recovery", "Select a matched result first.", parent=self.parent)
            return []

        history_ids = []
        for item_id in selected:
            index = int(self.tree.item(item_id, "tags")[0])
            match = self.matches[index]
            if self.tree.item(item_id, "values")[0] == "APPLIED":
                continue
            history_id = self.history_ids.get(match.file_id)
            if history_id is not None:
                history_ids.append(history_id)

        if not history_ids:
            messagebox.showinfo("Recovery", "The selected results have no safe database matches.", parent=self.parent)
        return history_ids

    def approve_selected(self):
        history_ids = self._selected_history_ids()
        if not history_ids:
            return
        try:
            from recovery.recovery_database import RecoveryDatabase
            RecoveryDatabase(self.app.current_db_path).set_match_approvals(history_ids, True)
            self.status_var.set(
                f"Approved {len(history_ids)} match(es). Apply approved matches when ready."
            )
        except Exception as exc:
            messagebox.showerror("Recovery", str(exc), parent=self.parent)

    def reject_selected(self):
        history_ids = self._selected_history_ids()
        if not history_ids:
            return
        try:
            from recovery.recovery_database import RecoveryDatabase
            RecoveryDatabase(self.app.current_db_path).set_match_approvals(
                history_ids, False, "Rejected in review"
            )
            self.status_var.set(f"Rejected {len(history_ids)} match(es).")
        except Exception as exc:
            messagebox.showerror("Recovery", str(exc), parent=self.parent)

    def apply_approved(self):
        if not self.batch_id:
            messagebox.showinfo("Recovery", "Scan and match files first.", parent=self.parent)
            return
        try:
            from recovery.recovery_database import RecoveryDatabase
            database = RecoveryDatabase(self.app.current_db_path)
            count = database.apply_batch(self.batch_id)
            self._refresh_applied_results(database.get_batch_matches(self.batch_id))
            # Applying a batch changes Files.storage_id.  Refresh the shared
            # storage-ID controls and the cached SQLite Viewer records
            # immediately, so the new ID is visible without requiring a tab
            # switch or app restart.
            self.app.load_storage_ids_from_db()
            self.app.load_db_records()
            self.app.update_db_statistics()
            self.app.update_status_bar_db_info()
            self.app.refresh_storage_capacity()
            self.status_var.set(f"Applied {count} approved matches transactionally.")
        except Exception as exc:
            messagebox.showerror("Recovery", str(exc), parent=self.parent)

    def _refresh_applied_results(self, history):
        """Update proposed-match rows after their database records are applied."""
        applied_by_file_id = {
            row["file_id"]: row
            for row in history
            if row["applied_at"] and not row["rolled_back_at"]
        }

        for item_id in self.tree.get_children():
            index = int(self.tree.item(item_id, "tags")[0])
            match = self.matches[index]
            row = applied_by_file_id.get(match.file_id)
            if row is None:
                continue

            values = list(self.tree.item(item_id, "values"))
            values[0] = "APPLIED"
            values[5] = (
                f"Applied to Storage ID: {row['proposed_storage_id']}"
            )
            self.tree.item(item_id, values=values, tags=(str(index), "applied"))

    def rollback_batch(self):
        if not self.batch_id:
            messagebox.showinfo("Recovery", "There is no recovery batch to roll back.", parent=self.parent)
            return
        try:
            from recovery.recovery_database import RecoveryDatabase
            count = RecoveryDatabase(self.app.current_db_path).rollback_batch(self.batch_id)
            self.app.refresh_storage_capacity()
            self.status_var.set(f"Rolled back {count} matches and restored their original values.")
        except Exception as exc:
            messagebox.showerror("Recovery", str(exc), parent=self.parent)

    def verify_batch(self):
        if not self.batch_id:
            messagebox.showinfo("Recovery", "There is no recovery batch to verify.", parent=self.parent)
            return
        try:
            from recovery.recovery_database import RecoveryDatabase
            result = RecoveryDatabase(self.app.current_db_path).verify_batch(self.batch_id)
            self.status_var.set(f"Verification: {result['status']} ({result['verified']}/{result['checked']} files).")
        except Exception as exc:
            messagebox.showerror("Recovery", str(exc), parent=self.parent)

    def _clear_results(self):
        for iid in self.tree.get_children():
            self.tree.delete(iid)
        self.inventory = []
        self.matches = []
        self.batch_id = None
        self.history_ids = {}
        for var in self.summary_vars.values():
            var.set("0")

    def export_csv(self):
        if not self.matches:
            messagebox.showinfo("Recovery", "There are no results to export.", parent=self.parent)
            return
        path = filedialog.asksaveasfilename(
            parent=self.parent, title="Export recovery results",
            defaultextension=".csv", filetypes=[("CSV files", "*.csv")]
        )
        if not path:
            return
        try:
            with open(path, "w", newline="", encoding="utf-8-sig") as stream:
                writer = csv.writer(stream)
                writer.writerow([
                    "Recovered Path", "Recovered Filename", "Recovered Size",
                    "Recovered SHA256", "Existing File ID", "Existing Filename",
                    "Existing Path", "Match Method", "Confidence", "Status", "Notes"
                ])
                for m in self.matches:
                    writer.writerow([
                        m.recovered.path, m.recovered.filename, m.recovered.size_bytes,
                        m.recovered.sha256 or "", m.file_id or "", m.db_filename or "",
                        m.db_path or "", m.method, m.confidence, m.status, m.notes
                    ])
            messagebox.showinfo("Recovery", f"Results exported:\n{path}", parent=self.parent)
        except OSError as exc:
            messagebox.showerror("Export error", str(exc), parent=self.parent)
