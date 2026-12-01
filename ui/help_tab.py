"""In-app user manual and help navigation for FileLister."""

from pathlib import Path
import re
import tkinter as tk
from tkinter import messagebox, ttk


class HelpTab:
    """Render the bundled Markdown manual inside the main application."""

    def __init__(self, app, parent, manual_path):
        self.app = app
        self.parent = parent
        self.manual_path = Path(manual_path)
        self._topic_positions = {}
        self._build_ui()
        self._load_manual()

    def _build_ui(self):
        outer = ttk.Frame(self.parent, padding=12)
        outer.pack(fill="both", expand=True)
        outer.columnconfigure(1, weight=1)
        outer.rowconfigure(1, weight=1)

        ttk.Label(
            outer, text="FileLister Help", font=("Segoe UI", 16, "bold")
        ).grid(row=0, column=0, columnspan=2, sticky="w")
        ttk.Label(
            outer,
            text="Use the topics on the left or search the complete application manual.",
            foreground="#667085",
        ).grid(row=0, column=1, sticky="w", padx=(12, 0), pady=(4, 0))

        navigation = ttk.LabelFrame(outer, text="Topics", padding=8)
        navigation.grid(row=1, column=0, sticky="nsew", pady=(10, 0))
        navigation.rowconfigure(1, weight=1)

        self.search_var = tk.StringVar()
        search = ttk.Entry(navigation, textvariable=self.search_var, width=26)
        search.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        search.bind("<Return>", lambda event: self._search_manual())
        navigation.columnconfigure(0, weight=1)

        self.topic_list = tk.Listbox(
            navigation,
            exportselection=False,
            activestyle="none",
            width=28,
            relief="flat",
            highlightthickness=0,
            font=("Segoe UI", 10),
        )
        self.topic_list.grid(row=1, column=0, sticky="nsew")
        self.topic_list.bind("<<ListboxSelect>>", self._topic_selected)

        document_frame = ttk.LabelFrame(outer, text="User manual", padding=6)
        document_frame.grid(row=1, column=1, sticky="nsew", padx=(12, 0), pady=(10, 0))
        document_frame.rowconfigure(0, weight=1)
        document_frame.columnconfigure(0, weight=1)

        self.document = tk.Text(
            document_frame,
            wrap="word",
            undo=False,
            padx=18,
            pady=14,
            borderwidth=0,
            font=("Segoe UI", 10),
            background="#FFFFFF",
            foreground="#25324B",
        )
        self.document.grid(row=0, column=0, sticky="nsew")
        scrollbar = ttk.Scrollbar(document_frame, orient="vertical", command=self.document.yview)
        scrollbar.grid(row=0, column=1, sticky="ns")
        self.document.configure(yscrollcommand=scrollbar.set)

        self.document.tag_configure("title", font=("Segoe UI", 20, "bold"), foreground="#163A5F", spacing3=8)
        self.document.tag_configure("h2", font=("Segoe UI", 14, "bold"), foreground="#1D5D8F", spacing1=14, spacing3=5)
        self.document.tag_configure("h3", font=("Segoe UI", 11, "bold"), foreground="#344054", spacing1=8, spacing3=3)
        self.document.tag_configure("bullet", lmargin1=20, lmargin2=38, spacing3=2)
        self.document.tag_configure("body", spacing3=4)
        self.document.tag_configure("rule", foreground="#98A2B3", spacing3=6)
        self.document.tag_configure("match", background="#FFF0B3", foreground="#7A4B00")
        self.document.configure(state="disabled")

        self.status_var = tk.StringVar(value="")
        ttk.Label(outer, textvariable=self.status_var).grid(
            row=2, column=0, columnspan=2, sticky="w", pady=(8, 0)
        )

        ttk.Button(navigation, text="Search", command=self._search_manual).grid(
            row=2, column=0, sticky="ew", pady=(8, 0)
        )

    def _load_manual(self):
        try:
            content = self.manual_path.read_text(encoding="utf-8")
        except OSError as exc:
            content = (
                "# FileLister Help\n\n"
                "The user manual could not be loaded.\n\n"
                f"File: {self.manual_path}\n\nError: {exc}"
            )
        self._render_markdown(content)

    def _render_markdown(self, content):
        self.document.configure(state="normal")
        self.document.delete("1.0", "end")
        self._topic_positions.clear()
        self.topic_list.delete(0, "end")

        for line in content.splitlines():
            if line.startswith("# "):
                self.document.insert("end", line[2:].strip() + "\n", "title")
            elif line.startswith("## "):
                topic = line[3:].strip()
                index = self.document.index("end-1c")
                self._topic_positions[topic] = index
                self.topic_list.insert("end", topic)
                self.document.insert("end", topic + "\n", "h2")
            elif line.startswith("### "):
                self.document.insert("end", line[4:].strip() + "\n", "h3")
            elif re.match(r"^[-*] ", line):
                self.document.insert("end", "• " + line[2:] + "\n", "bullet")
            elif re.match(r"^\d+\. ", line):
                self.document.insert("end", line + "\n", "bullet")
            elif line.strip() == "---":
                self.document.insert("end", "────────────────────────────\n", "rule")
            else:
                self.document.insert("end", line + "\n", "body")

        self.document.configure(state="disabled")
        if self.topic_list.size():
            self.topic_list.selection_set(0)
            self.topic_list.activate(0)

    def _topic_selected(self, _event=None):
        selected = self.topic_list.curselection()
        if not selected:
            return
        topic = self.topic_list.get(selected[0])
        position = self._topic_positions.get(topic)
        if position:
            self.document.see(position)

    def _search_manual(self):
        query = self.search_var.get().strip()
        self.document.configure(state="normal")
        self.document.tag_remove("match", "1.0", "end")
        if not query:
            self.document.configure(state="disabled")
            self.status_var.set("Enter a word or phrase to search the manual.")
            return

        start = "1.0"
        matches = 0
        while True:
            position = self.document.search(query, start, stopindex="end", nocase=True)
            if not position:
                break
            end = f"{position}+{len(query)}c"
            self.document.tag_add("match", position, end)
            if matches == 0:
                self.document.see(position)
            start = end
            matches += 1
        self.document.configure(state="disabled")
        self.status_var.set(f"Found {matches} match{'es' if matches != 1 else ''} for “{query}”.")

