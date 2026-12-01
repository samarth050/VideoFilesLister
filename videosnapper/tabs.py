"""
VideoSnapper features integrated into FileLister Portable.

This module contains the two original VideoSnapper workflows:
1. Contact Sheet
2. Cover Creator

It deliberately does not create a second Tk root.  The parent FileLister
window owns the Notebook and application lifetime.
"""
import os
import shutil
import tempfile
import threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, colorchooser
import tkinter.font as tkfont

from PIL import Image, ImageTk, ImageFont, ImageDraw, ImageOps

from .worker import (
    DEFAULT_CONTACT_SHEET_COLS,
    DEFAULT_CONTACT_SHEET_ROWS,
    generate_sheet,
)


class VideoSnapperTabs:
    """Owns the Contact Sheet and Cover Creator tabs."""

    def __init__(self, app, notebook):
        self.app = app
        self.root = app.root
        self.notebook = notebook

        settings = app.load_settings()
        self.video_var = tk.StringVar(value=settings.get("videosnapper_video", ""))
        self.output_var = tk.StringVar(value=settings.get("videosnapper_output_folder", ""))
        self.rows_var = tk.IntVar(
            value=int(settings.get("videosnapper_rows", DEFAULT_CONTACT_SHEET_ROWS))
        )
        self.cols_var = tk.IntVar(
            value=int(settings.get("videosnapper_cols", DEFAULT_CONTACT_SHEET_COLS))
        )
        self.format_var = tk.StringVar(value=settings.get("videosnapper_format", "JPEG"))

        self.preview_file = None
        self.cover_preview_file = None
        self.snapshot_paths = []
        self.snapshot_var = tk.StringVar()
        self.font_color_var = tk.StringVar(value="white")
        self.accent_color_var = tk.StringVar(value=settings.get("videosnapper_accent_color", "#F59E0B"))
        self.font_family_var = tk.StringVar(value=settings.get("videosnapper_font_family", "DejaVu Sans"))
        self.text_align_var = tk.StringVar(value=settings.get("videosnapper_text_align", "Center"))
        self.cover_preset_var = tk.StringVar(value=settings.get("videosnapper_cover_preset", "Portrait 2:3"))
        self.overlay_var = tk.StringVar(value=settings.get("videosnapper_overlay", "Bottom fade"))
        self.overlay_opacity_var = tk.IntVar(value=int(settings.get("videosnapper_overlay_opacity", 72)))
        self.badge_var = tk.StringVar(value=settings.get("videosnapper_badge", ""))
        self.frame_var = tk.BooleanVar(value=bool(settings.get("videosnapper_frame", True)))
        self.cover_sample_font = tkfont.Font(family="Arial", size=48)
        self._generation_running = False
        self._video_path_request = 0

        self.contact_tab = ttk.Frame(notebook, style="Main.TFrame")
        self.cover_tab = ttk.Frame(notebook, style="Main.TFrame")
        notebook.add(self.contact_tab, text="Contact Sheet")
        notebook.add(self.cover_tab, text="Cover Creator")

        self._build_contact_tab()
        self._build_cover_tab()

    # ---------- UI ----------
    def _build_contact_tab(self):
        container = ttk.Frame(self.contact_tab)
        container.pack(fill="both", expand=True, padx=12, pady=12)
        container.columnconfigure(0, weight=0)
        container.columnconfigure(1, weight=1)
        container.rowconfigure(0, weight=1)

        controls = ttk.LabelFrame(container, text="Contact Sheet Settings", padding=10)
        controls.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        controls.columnconfigure(1, weight=1)

        ttk.Label(controls, text="Video File").grid(row=0, column=0, sticky="w", pady=3)
        self.video_entry = ttk.Entry(controls, textvariable=self.video_var, width=58)
        self.video_entry.grid(row=0, column=1, sticky="ew", pady=3)
        self._enable_optional_drop(self.video_entry)
        ttk.Button(controls, text="Browse", command=self.select_video).grid(row=0, column=2, padx=(8, 0))

        ttk.Label(controls, text="Output Folder").grid(row=1, column=0, sticky="w", pady=3)
        ttk.Entry(controls, textvariable=self.output_var, width=58).grid(row=1, column=1, sticky="ew", pady=3)
        ttk.Button(controls, text="Browse", command=self.select_output).grid(row=1, column=2, padx=(8, 0))

        ttk.Label(controls, text="Rows").grid(row=2, column=0, sticky="w", pady=3)
        ttk.Spinbox(controls, from_=1, to=20, textvariable=self.rows_var, width=7).grid(row=2, column=1, sticky="w", pady=3)
        ttk.Label(controls, text="Cols").grid(row=2, column=2, sticky="w", padx=(8, 0))
        ttk.Spinbox(controls, from_=1, to=20, textvariable=self.cols_var, width=7).grid(row=2, column=2, sticky="e", pady=3)

        actions = ttk.Frame(controls)
        actions.grid(row=3, column=0, columnspan=3, sticky="w", pady=(10, 4))
        ttk.Button(actions, text="Generate", command=self.start_generation).pack(side="left", padx=(0, 5))
        self.save_button = ttk.Button(actions, text="Save", command=self.save_preview, state="disabled")
        self.save_button.pack(side="left", padx=(0, 5))
        ttk.Button(actions, text="Reset", command=self.reset_form).pack(side="left")

        ttk.Separator(controls, orient="horizontal").grid(row=4, column=0, columnspan=3, sticky="ew", pady=10)
        self.progress = ttk.Progressbar(controls, length=280, maximum=100)
        self.progress.grid(row=5, column=0, columnspan=3, sticky="ew")
        self.status = ttk.Label(controls, text="Ready")
        self.status.grid(row=6, column=0, columnspan=3, sticky="w", pady=(6, 2))
        self.stats_label = ttk.Label(controls, text="Contact preview stats: none")
        self.stats_label.grid(row=7, column=0, columnspan=3, sticky="w")

        preview_frame = ttk.LabelFrame(container, text="Contact Sheet Preview")
        preview_frame.grid(row=0, column=1, sticky="nsew")
        self.sheet_preview = ttk.Label(preview_frame, anchor="center")
        self.sheet_preview.pack(fill="both", expand=True, padx=8, pady=8)

    def _build_cover_tab(self):
        container = ttk.Frame(self.cover_tab)
        container.pack(fill="both", expand=True, padx=12, pady=12)
        container.columnconfigure(0, weight=0, minsize=330)
        container.columnconfigure(1, weight=1)
        container.rowconfigure(0, weight=1)

        controls = ttk.LabelFrame(container, text="Design studio", padding=10)
        controls.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        controls.columnconfigure(1, weight=1)

        hint = ttk.Label(
            controls,
            text="Build a polished cover from any generated snapshot.",
            wraplength=300,
            foreground="#667085",
        )
        hint.grid(row=0, column=0, columnspan=4, sticky="w", pady=(0, 8))

        source = ttk.LabelFrame(controls, text="Source", padding=8)
        source.grid(row=1, column=0, columnspan=4, sticky="ew", pady=(0, 8))
        source.columnconfigure(1, weight=1)
        ttk.Label(source, text="Video file").grid(row=0, column=0, sticky="w", pady=3)
        self.cover_video_entry = ttk.Entry(source, textvariable=self.video_var, width=42)
        self.cover_video_entry.grid(row=0, column=1, sticky="ew", pady=3)
        self._enable_optional_drop(self.cover_video_entry)
        ttk.Button(source, text="Browse", command=self.select_video).grid(row=0, column=2, padx=(8, 0))

        ttk.Label(source, text="Output folder").grid(row=1, column=0, sticky="w", pady=3)
        ttk.Entry(source, textvariable=self.output_var, width=42).grid(row=1, column=1, sticky="ew", pady=3)
        ttk.Button(source, text="Browse", command=self.select_output).grid(row=1, column=2, padx=(8, 0))

        ttk.Button(source, text="Generate snapshots", command=self.start_generation).grid(row=2, column=0, sticky="w", pady=(8, 3))
        ttk.Label(source, text="Snapshot").grid(row=2, column=1, sticky="e", pady=(8, 3), padx=(8, 4))
        self.snapshot_cb = ttk.Combobox(source, textvariable=self.snapshot_var, values=[], state="readonly", width=16)
        self.snapshot_cb.grid(row=2, column=2, pady=(8, 3), sticky="e")
        self.snapshot_cb.bind("<<ComboboxSelected>>", lambda event: self.on_snapshot_selected())

        type_frame = ttk.LabelFrame(controls, text="Typography", padding=8)
        type_frame.grid(row=2, column=0, columnspan=4, sticky="ew", pady=(0, 8))
        type_frame.columnconfigure(1, weight=1)
        ttk.Label(type_frame, text="Title").grid(row=0, column=0, sticky="w", pady=3)
        self.title_var = tk.StringVar()
        ttk.Entry(type_frame, textvariable=self.title_var, width=38).grid(row=0, column=1, columnspan=3, sticky="ew", pady=3)

        ttk.Label(type_frame, text="Subtitle").grid(row=1, column=0, sticky="w", pady=3)
        self.subtitle_var = tk.StringVar()
        ttk.Entry(type_frame, textvariable=self.subtitle_var, width=38).grid(row=1, column=1, columnspan=3, sticky="ew", pady=3)

        ttk.Label(type_frame, text="Font").grid(row=2, column=0, sticky="w", pady=3)
        self.font_cb = ttk.Combobox(type_frame, textvariable=self.font_family_var, values=["DejaVu Sans", "Arial", "Liberation Sans", "DejaVu Serif", "Georgia"], state="readonly", width=18)
        self.font_cb.grid(row=2, column=1, sticky="ew", pady=3)
        self.font_cb.bind("<<ComboboxSelected>>", lambda event: self._cover_style_changed())
        ttk.Label(type_frame, text="Align").grid(row=2, column=2, sticky="e", padx=(8, 4))
        self.align_cb = ttk.Combobox(type_frame, textvariable=self.text_align_var, values=["Left", "Center", "Right"], state="readonly", width=9)
        self.align_cb.grid(row=2, column=3, sticky="e", pady=3)
        self.align_cb.bind("<<ComboboxSelected>>", lambda event: self._cover_style_changed())

        ttk.Label(type_frame, text="Title size").grid(row=3, column=0, sticky="w", pady=3)
        self.title_size = tk.IntVar(value=48)
        self.title_size.trace_add("write", lambda *args: self._cover_style_changed())
        ttk.Spinbox(type_frame, from_=8, to=200, textvariable=self.title_size, width=7).grid(row=3, column=1, sticky="w", pady=3)

        ttk.Label(type_frame, text="Subtitle size").grid(row=3, column=2, sticky="e", padx=(8, 4))
        self.subtitle_size = tk.IntVar(value=24)
        self.subtitle_size.trace_add("write", lambda *args: self._cover_style_changed())
        ttk.Spinbox(type_frame, from_=8, to=200, textvariable=self.subtitle_size, width=7).grid(row=3, column=3, sticky="e", pady=3)

        ttk.Label(type_frame, text="Text color").grid(row=4, column=0, sticky="w", pady=3)
        ttk.Entry(type_frame, textvariable=self.font_color_var, width=12).grid(row=4, column=1, sticky="w", pady=3)
        ttk.Button(type_frame, text="Choose", command=self.choose_font_color).grid(row=4, column=2, sticky="e", padx=(8, 0), pady=3)
        self.color_swatch = tk.Label(type_frame, width=3, background="white", relief="groove", borderwidth=1)
        self.color_swatch.grid(row=4, column=3, sticky="e", padx=(8, 0), pady=3)

        style_frame = ttk.LabelFrame(controls, text="Look & feel", padding=8)
        style_frame.grid(row=3, column=0, columnspan=4, sticky="ew", pady=(0, 8))
        style_frame.columnconfigure(1, weight=1)
        ttk.Label(style_frame, text="Canvas").grid(row=0, column=0, sticky="w", pady=3)
        self.preset_cb = ttk.Combobox(style_frame, textvariable=self.cover_preset_var, values=["Portrait 2:3", "Square 1:1", "Landscape 16:9"], state="readonly", width=20)
        self.preset_cb.grid(row=0, column=1, columnspan=2, sticky="ew", pady=3)
        self.preset_cb.bind("<<ComboboxSelected>>", lambda event: self._cover_style_changed())
        ttk.Label(style_frame, text="Layout").grid(row=1, column=0, sticky="w", pady=3)
        self.layout_cb = ttk.Combobox(style_frame, values=["Center Title", "Top Banner", "Bottom Banner", "Bottom Fade", "Minimal"], state="readonly", width=20)
        self.layout_cb.current(0)
        self.layout_cb.grid(row=1, column=1, columnspan=2, sticky="ew", pady=3)
        self.layout_cb.bind("<<ComboboxSelected>>", lambda event: self._cover_style_changed())
        ttk.Label(style_frame, text="Overlay").grid(row=2, column=0, sticky="w", pady=3)
        self.overlay_cb = ttk.Combobox(style_frame, textvariable=self.overlay_var, values=["None", "Bottom fade", "Darken", "Top fade"], state="readonly", width=20)
        self.overlay_cb.grid(row=2, column=1, columnspan=2, sticky="ew", pady=3)
        self.overlay_cb.bind("<<ComboboxSelected>>", lambda event: self._cover_style_changed())
        ttk.Label(style_frame, text="Overlay strength").grid(row=3, column=0, sticky="w", pady=3)
        ttk.Scale(style_frame, from_=0, to=100, variable=self.overlay_opacity_var, command=lambda value: self._cover_style_changed()).grid(row=3, column=1, sticky="ew", pady=3)
        ttk.Label(style_frame, textvariable=self.overlay_opacity_var, width=4).grid(row=3, column=2, sticky="e")
        ttk.Label(style_frame, text="Accent").grid(row=4, column=0, sticky="w", pady=3)
        ttk.Entry(style_frame, textvariable=self.accent_color_var, width=12).grid(row=4, column=1, sticky="w", pady=3)
        ttk.Button(style_frame, text="Choose", command=self.choose_accent_color).grid(row=4, column=2, sticky="e", pady=3)
        ttk.Label(style_frame, text="Badge").grid(row=5, column=0, sticky="w", pady=3)
        ttk.Entry(style_frame, textvariable=self.badge_var, width=20).grid(row=5, column=1, columnspan=2, sticky="ew", pady=3)
        ttk.Checkbutton(style_frame, text="Add accent frame", variable=self.frame_var, command=self._cover_style_changed).grid(row=6, column=0, columnspan=3, sticky="w", pady=(4, 0))

        self.font_sample = ttk.Label(controls, text="Font sample", foreground=self.font_color_var.get(), font=self.cover_sample_font)
        self.font_sample.grid(row=4, column=0, columnspan=4, sticky="w", pady=(0, 8))

        actions = ttk.Frame(controls)
        actions.grid(row=5, column=0, columnspan=4, sticky="w")
        ttk.Button(actions, text="Preview cover", command=self.compose_cover_preview).pack(side="left", padx=(0, 5))
        ttk.Button(actions, text="Reset", command=self.reset_cover_tab).pack(side="left", padx=(0, 5))
        self.save_cover_button = ttk.Button(actions, text="Save cover image", command=self.save_cover, state="disabled")
        self.save_cover_button.pack(side="left")

        preview_frame = ttk.LabelFrame(container, text="Cover Preview")
        preview_frame.grid(row=0, column=1, sticky="nsew")
        self.cover_preview = ttk.Label(preview_frame, anchor="center")
        self.cover_preview.pack(fill="both", expand=True, padx=8, pady=8)
        self.cover_stats_label = ttk.Label(preview_frame, text="Cover preview stats: none")
        self.cover_stats_label.pack(pady=(0, 6))

        self._cover_style_changed()

    def _enable_optional_drop(self, widget):
        """Preserve VideoSnapper drag/drop when tkinterdnd2 is installed.

        FileLister does not require tkinterdnd2, so the integrated application
        remains fully usable without adding that dependency.
        """
        try:
            from tkinterdnd2 import DND_FILES
            widget.drop_target_register(DND_FILES)
            widget.dnd_bind("<<Drop>>", self._on_drop)
        except Exception:
            pass

    def _on_drop(self, event):
        data = event.data.strip()
        if data.startswith("{") and data.endswith("}"):
            data = data[1:-1]
        self.video_var.set(data)

    # ---------- File selection ----------
    def populate_video_path_from_selected_record(self):
        self._video_path_request += 1
        request_id = self._video_path_request
        file_id = self.app.selected_file_id
        if file_id is None or not self.app.current_db_path:
            return

        try:
            conn = self.app.get_connection()
            try:
                row = conn.execute(
                    "SELECT file_name, extension, size_bytes, storage_id, full_path "
                    "FROM Files WHERE id = ?",
                    (file_id,),
                ).fetchone()
            finally:
                conn.close()
        except Exception as exc:
            messagebox.showerror("Video Path Lookup Failed", str(exc), parent=self.root)
            return

        if not row:
            return

        file_name, extension, size_bytes, storage_id, full_path = row
        storage_id = (storage_id or "").strip()
        if not storage_id:
            return

        previous_path = self.video_var.get()
        threading.Thread(
            target=self._find_selected_video_path,
            args=(
                request_id, file_id, previous_path, file_name, extension,
                size_bytes, storage_id, full_path,
            ),
            daemon=True,
        ).start()

    def _find_selected_video_path(
        self, request_id, file_id, previous_path, file_name, extension,
        size_bytes, storage_id, full_path
    ):
        try:
            video_path = self.app.find_video_path_for_storage(
                file_name, extension, size_bytes, storage_id, full_path
            )
            self.root.after(
                0,
                lambda: self._apply_selected_video_path(
                    request_id, file_id, previous_path, storage_id, video_path
                ),
            )
        except Exception as exc:
            self.root.after(
                0,
                lambda error=exc: messagebox.showerror(
                    "Video Path Lookup Failed", str(error), parent=self.root
                ),
            )

    def _apply_selected_video_path(
        self, request_id, file_id, previous_path, storage_id, video_path
    ):
        if request_id != self._video_path_request:
            return
        if self.app.selected_file_id != file_id:
            return
        if self.video_var.get() != previous_path:
            return
        if self.notebook.tab(self.notebook.select(), "text") not in (
            "Contact Sheet", "Cover Creator"
        ):
            return

        if video_path:
            self.video_var.set(video_path)
            self.status.configure(text=f"Selected video loaded from {storage_id}.")
        else:
            self.status.configure(
                text=f"Selected video not found on attached storage '{storage_id}'."
            )

    def select_video(self):
        path = filedialog.askopenfilename(
            title="Select Video",
            filetypes=[
                ("Video files", "*.mp4 *.mkv *.avi *.mov *.mpg *.mpeg *.wmv *.flv *.webm *.m4v *.3gp *.ts *.divx"),
                ("All files", "*.*"),
            ],
        )
        if path:
            self.video_var.set(path)

    def select_output(self):
        folder = filedialog.askdirectory(title="Select Output Folder")
        if folder:
            self.output_var.set(folder)

    # ---------- Generation ----------
    def start_generation(self):
        if self._generation_running:
            messagebox.showinfo("Busy", "VideoSnapper is already generating snapshots.", parent=self.root)
            return

        video = self.video_var.get().strip()
        if not video:
            messagebox.showerror("Missing video file", "Please select a video file before generating.", parent=self.root)
            return
        if not os.path.isfile(video):
            messagebox.showerror("Invalid video file", "The selected video path must be a file.", parent=self.root)
            return

        try:
            rows = max(1, min(20, int(self.rows_var.get())))
            cols = max(1, min(20, int(self.cols_var.get())))
            self.rows_var.set(rows)
            self.cols_var.set(cols)
        except Exception:
            messagebox.showerror("Invalid grid", "Rows and columns must be valid numbers.", parent=self.root)
            return

        self.snapshot_paths = []
        self.snapshot_var.set("")
        self.snapshot_cb.configure(values=[])
        self.preview_file = None
        self.save_button.configure(state="disabled")
        self.progress.configure(value=0)
        self.status.configure(text="Starting...")
        self._generation_running = True

        threading.Thread(
            target=self._generate_worker,
            args=(video, rows, cols),
            daemon=True,
        ).start()

    def _generate_worker(self, video, rows, cols):
        name = os.path.splitext(os.path.basename(video))[0]
        preview = os.path.join(tempfile.gettempdir(), f"{name}_preview.jpg")
        try:
            generate_sheet(
                video, preview, rows, cols,
                self.update_progress, self.update_status,
                frame_callback=self._collect_snapshot,
            )
            self.preview_file = preview
            self.root.after(0, self._generation_complete)
        except Exception as exc:
            self.root.after(0, lambda exc=exc: self._generation_failed(exc))

    def generate_contact_sheet_for_cover(self, video, on_complete):
        if self._generation_running:
            messagebox.showinfo("Busy", "VideoSnapper is already generating snapshots.", parent=self.root)
            return
        if not os.path.isfile(video):
            messagebox.showerror("Invalid video file", "The selected video path must be a file.", parent=self.root)
            return

        try:
            rows = max(1, min(20, int(self.rows_var.get())))
            cols = max(1, min(20, int(self.cols_var.get())))
        except Exception:
            messagebox.showerror("Invalid grid", "Rows and columns must be valid numbers.", parent=self.root)
            return

        output_file = tempfile.NamedTemporaryFile(suffix="_contact_sheet.jpg", delete=False).name
        self._generation_running = True
        self.progress.configure(value=0)
        self.status.configure(text="Generating Cover 2 contact sheet...")
        threading.Thread(
            target=self._generate_cover_sheet_worker,
            args=(video, output_file, rows, cols, on_complete),
            daemon=True,
        ).start()

    def _generate_cover_sheet_worker(self, video, output_file, rows, cols, on_complete):
        try:
            generate_sheet(video, output_file, rows, cols, self.update_progress, self.update_status)
            self.root.after(0, lambda: self._cover_sheet_generation_complete(output_file, on_complete))
        except Exception as exc:
            try:
                os.remove(output_file)
            except OSError:
                pass
            self.root.after(0, lambda exc=exc: self._generation_failed(exc))

    def _cover_sheet_generation_complete(self, output_file, on_complete):
        self._generation_running = False
        self.status.configure(text="Ready")
        on_complete(output_file)

    def _generation_complete(self):
        self._generation_running = False
        self.show_preview(self.preview_file, self.sheet_preview)
        self.update_preview_stats(self.preview_file, self.stats_label)
        self.update_snapshot_selector()
        self.save_button.configure(state="normal")
        self.status.configure(text="Ready")

    def _generation_failed(self, exc):
        self._generation_running = False
        self.progress.configure(value=0)
        self.status.configure(text="Generation failed")
        messagebox.showerror(
            "Contact Sheet Generation Failed",
            f"Could not generate the contact sheet.\n\n{exc}",
            parent=self.root,
        )

    def update_progress(self, value):
        self.root.after(0, lambda: self.progress.configure(value=max(0, min(100, float(value)))))

    def update_status(self, text):
        self.root.after(0, lambda: self.status.configure(text=str(text)))

    def show_preview(self, image_file, preview_widget):
        try:
            with Image.open(image_file) as img:
                preview = img.copy()
            preview.thumbnail((760, 650), Image.LANCZOS)
            photo = ImageTk.PhotoImage(preview)
        except Exception as exc:
            self.update_status(f"Preview failed: {exc}")
            return
        preview_widget.configure(image=photo)
        preview_widget.image = photo

    def update_preview_stats(self, image_file, stats_label=None):
        stats_label = stats_label or self.stats_label
        if not image_file or not os.path.exists(image_file):
            stats = "Preview stats: none"
        else:
            try:
                with Image.open(image_file) as img:
                    width, height = img.size
                kb = os.path.getsize(image_file) / 1024
                stats = f"Preview image: {width}x{height}, {kb:.1f} KB"
            except Exception:
                stats = "Preview stats unavailable"
        stats_label.configure(text=stats)

    def _collect_snapshot(self, path):
        self.snapshot_paths.append(path)

    def on_snapshot_selected(self):
        index = self.snapshot_cb.current()
        if 0 <= index < len(self.snapshot_paths):
            self.show_preview(self.snapshot_paths[index], self.cover_preview)
            self.update_preview_stats(self.snapshot_paths[index], self.cover_stats_label)

    def update_snapshot_selector(self):
        values = [f"Snapshot {i + 1}" for i in range(len(self.snapshot_paths))]
        self.snapshot_cb.configure(values=values)
        if values:
            self.snapshot_var.set(values[0])
            self.snapshot_cb.current(0)
            self.on_snapshot_selected()
        else:
            self.snapshot_var.set("")

    # ---------- Contact sheet save/reset ----------
    def save_preview(self):
        if not self.preview_file or not os.path.exists(self.preview_file):
            messagebox.showerror("No preview", "Generate a preview before saving.", parent=self.root)
            return
        output = self.output_var.get().strip()
        if not output:
            messagebox.showerror("Missing output folder", "Please select an output folder before saving.", parent=self.root)
            return
        if not os.path.isdir(output):
            messagebox.showerror("Invalid output folder", "The selected output folder does not exist.", parent=self.root)
            return

        name = os.path.splitext(os.path.basename(self.video_var.get().strip()))[0]
        output_file = os.path.join(output, f"{name}_csheet.jpg")
        try:
            shutil.copy2(self.preview_file, output_file)
        except Exception as exc:
            messagebox.showerror("Save failed", f"Could not save the image: {exc}", parent=self.root)
            return
        messagebox.showinfo("Saved", f"Saved preview to:\n{output_file}", parent=self.root)
        self.update_status("Saved preview")

    def reset_form(self):
        self.video_var.set("")
        self.output_var.set("")
        self.stats_label.configure(text="Contact preview stats: none")
        self.status.configure(text="Ready")
        self.progress.configure(value=0)
        self.sheet_preview.configure(image="")
        self.sheet_preview.image = None
        self.preview_file = None
        self.snapshot_paths = []
        self.snapshot_cb.configure(values=[])
        self.snapshot_var.set("")
        self.save_button.configure(state="disabled")

    # ---------- Cover creator ----------
    def choose_font_color(self):
        chosen = colorchooser.askcolor(color=self.font_color_var.get(), title="Choose font color", parent=self.root)
        if chosen and chosen[1]:
            self.font_color_var.set(chosen[1])
            self._cover_style_changed()

    def choose_accent_color(self):
        chosen = colorchooser.askcolor(color=self.accent_color_var.get(), title="Choose accent color", parent=self.root)
        if chosen and chosen[1]:
            self.accent_color_var.set(chosen[1])
            self._cover_style_changed()

    def _cover_style_changed(self):
        try:
            self.cover_sample_font.configure(size=max(8, int(self.title_size.get())))
        except Exception:
            pass
        try:
            self.font_sample.configure(
                foreground=self.font_color_var.get(),
                text=f"Sample Title {self.title_size.get()} / Subtitle {self.subtitle_size.get()}",
            )
            self.color_swatch.configure(background=self.font_color_var.get())
        except Exception:
            pass
        if self.cover_preview_file and os.path.exists(self.cover_preview_file):
            self.compose_cover_preview()

    def reset_cover_tab(self):
        self.title_var.set("")
        self.subtitle_var.set("")
        self.title_size.set(48)
        self.subtitle_size.set(24)
        self.font_color_var.set("white")
        self.accent_color_var.set("#F59E0B")
        self.font_family_var.set("DejaVu Sans")
        self.text_align_var.set("Center")
        self.cover_preset_var.set("Portrait 2:3")
        self.overlay_var.set("Bottom fade")
        self.overlay_opacity_var.set(72)
        self.badge_var.set("")
        self.frame_var.set(True)
        self.layout_cb.current(0)
        self.cover_preview_file = None
        self.cover_preview.configure(image="")
        self.cover_preview.image = None
        self.save_cover_button.configure(state="disabled")
        self.update_preview_stats("", self.cover_stats_label)

    def compose_cover_preview(self):
        if not self.preview_file or not os.path.exists(self.preview_file):
            messagebox.showerror(
                "No snapshots",
                "Generate snapshots first by clicking 'Generate' or 'Generate Snapshots'.",
                parent=self.root,
            )
            return

        start_file = self.preview_file
        idx = self.snapshot_cb.current()
        if 0 <= idx < len(self.snapshot_paths):
            start_file = self.snapshot_paths[idx]

        try:
            with Image.open(start_file) as base:
                cover = base.copy().convert("RGB")

            target_width, target_height = {
                "Portrait 2:3": (420, 630),
                "Square 1:1": (640, 640),
                "Landscape 16:9": (720, 405),
            }.get(self.cover_preset_var.get(), (420, 630))
            cover = ImageOps.fit(cover, (target_width, target_height), Image.LANCZOS, centering=(0.5, 0.5))
            w, h = cover.size
            draw = ImageDraw.Draw(cover)

            def _text_size(d, txt, fnt):
                try:
                    bbox = d.textbbox((0, 0), txt, font=fnt)
                    return bbox[2] - bbox[0], bbox[3] - bbox[1]
                except Exception:
                    return fnt.getsize(txt)

            def _load_font(size, bold=False):
                family = self.font_family_var.get().strip()
                names = {
                    "DejaVu Sans": ("DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"),
                    "Arial": ("arialbd.ttf" if bold else "arial.ttf"),
                    "Liberation Sans": ("LiberationSans-Bold.ttf" if bold else "LiberationSans-Regular.ttf"),
                    "DejaVu Serif": ("DejaVuSerif-Bold.ttf" if bold else "DejaVuSerif.ttf"),
                    "Georgia": ("georgiab.ttf" if bold else "georgia.ttf"),
                }
                preferred = names.get(family, family)
                for font_name in (preferred, "arialbd.ttf" if bold else "arial.ttf", "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf", "LiberationSans-Regular.ttf"):
                    try:
                        return ImageFont.truetype(font_name, size)
                    except Exception:
                        continue
                return ImageFont.load_default()

            def _fit_font(text, desired_size, max_width, max_height=None, bold=False):
                if not text:
                    return _load_font(desired_size, bold)
                for size in range(max(8, desired_size), 7, -1):
                    font = _load_font(size, bold)
                    tw, th = _text_size(draw, text, font)
                    if tw <= max_width and (max_height is None or th <= max_height):
                        return font
                return _load_font(8, bold)

            def _text_x(text, font):
                tw, _ = _text_size(draw, text, font)
                align = self.text_align_var.get()
                if align == "Left":
                    return margin
                if align == "Right":
                    return w - margin - tw
                return (w - tw) / 2

            def _draw_label(text, font, y, fill=text_color):
                if text:
                    draw.text((_text_x(text, font), y), text, font=font, fill=fill,
                              stroke_width=max(0, int(font.size / 24)), stroke_fill=(0, 0, 0))

            # Add a readable treatment without destroying the source frame.
            overlay = self.overlay_var.get()
            opacity = max(0, min(100, int(self.overlay_opacity_var.get())))
            if overlay != "None" and opacity:
                layer = Image.new("RGBA", cover.size, (0, 0, 0, 0))
                pixels = layer.load()
                for y in range(h):
                    if overlay == "Darken":
                        alpha = int(opacity * 255 / 100)
                    elif overlay == "Top fade":
                        alpha = int(opacity * 255 / 100 * max(0, 1 - y / max(1, h * 0.65)))
                    else:
                        alpha = int(opacity * 255 / 100 * min(1, y / max(1, h * 0.65)))
                    for x in range(w):
                        pixels[x, y] = (0, 0, 0, alpha)
                cover = Image.alpha_composite(cover.convert("RGBA"), layer).convert("RGB")
                draw = ImageDraw.Draw(cover)

            title = self.title_var.get().strip()
            subtitle = self.subtitle_var.get().strip()
            layout = self.layout_cb.get()
            text_color = self.font_color_var.get() or "white"
            margin = int(w * 0.05)
            max_width = max(w - 2 * margin, 1)

            title_font = _fit_font(title, int(self.title_size.get()), max_width, int(h * 0.25), bold=True)
            subtitle_font = _fit_font(subtitle, int(self.subtitle_size.get()), max_width, int(h * 0.20))
            accent = self.accent_color_var.get() or "#F59E0B"

            badge = self.badge_var.get().strip()
            if badge:
                badge_font = _fit_font(badge, max(12, int(h * 0.035)), max_width * 0.7, int(h * 0.08), bold=True)
                bw, bh = _text_size(draw, badge, badge_font)
                bx = margin if self.text_align_var.get() != "Right" else w - margin - bw - 20
                draw.rounded_rectangle([bx, margin, bx + bw + 20, margin + bh + 14], radius=8, fill=accent)
                draw.text((bx + 10, margin + 6), badge, font=badge_font, fill=(20, 20, 20))

            if layout == "Center Title":
                _draw_label(title, title_font, h * 0.30)
                _draw_label(subtitle, subtitle_font, h * 0.42)
            elif layout == "Top Banner":
                banner_h = int(h * 0.25)
                draw.rectangle([0, 0, w, banner_h], fill=(0, 0, 0))
                _draw_label(title, title_font, banner_h * 0.22)
                _draw_label(subtitle, subtitle_font, banner_h * 0.64)
            elif layout == "Bottom Banner":
                banner_h = int(h * 0.25)
                draw.rectangle([0, h - banner_h, w, h], fill=(0, 0, 0))
                y = h - banner_h + banner_h * 0.20
                _draw_label(title, title_font, y)
                _draw_label(subtitle, subtitle_font, y + banner_h * 0.42)

            if layout == "Bottom Fade":
                _draw_label(title, title_font, h * 0.68)
                _draw_label(subtitle, subtitle_font, h * 0.84)
            elif layout == "Minimal":
                _draw_label(title, title_font, h * 0.08)
                _draw_label(subtitle, subtitle_font, h * 0.08 + int(h * 0.12))

            if self.frame_var.get():
                inset = max(6, int(min(w, h) * 0.018))
                draw.rounded_rectangle([inset, inset, w - inset, h - inset], radius=max(4, inset), outline=accent, width=max(2, inset // 2))

            name = os.path.splitext(os.path.basename(self.video_var.get().strip()))[0]
            self.cover_preview_file = os.path.join(tempfile.gettempdir(), f"{name}_cover_preview.jpg")
            cover.save(self.cover_preview_file, quality=95)

            self.show_preview(self.cover_preview_file, self.cover_preview)
            self.update_preview_stats(self.cover_preview_file, self.cover_stats_label)
            self.save_cover_button.configure(state="normal")
        except Exception as exc:
            messagebox.showerror("Preview failed", f"Could not compose cover preview: {exc}", parent=self.root)

    def save_cover(self):
        if not self.cover_preview_file or not os.path.exists(self.cover_preview_file):
            messagebox.showerror("No cover", "Generate and preview the cover first before saving.", parent=self.root)
            return
        output = self.output_var.get().strip()
        if not output:
            messagebox.showerror("Missing output folder", "Please select an output folder before saving.", parent=self.root)
            return
        if not os.path.isdir(output):
            messagebox.showerror("Invalid output folder", "The selected output folder does not exist.", parent=self.root)
            return

        name = os.path.splitext(os.path.basename(self.video_var.get().strip()))[0]
        output_file = os.path.join(output, f"{name}_cover.jpg")
        try:
            shutil.copy2(self.cover_preview_file, output_file)
        except Exception as exc:
            messagebox.showerror("Save failed", f"Could not save the cover image: {exc}", parent=self.root)
            return
        messagebox.showinfo("Saved", f"Saved cover to:\n{output_file}", parent=self.root)
        self.update_status("Saved cover image")

    # ---------- Persistence ----------
    def save_settings(self):
        self.app.save_settings({
            "videosnapper_video": self.video_var.get().strip(),
            "videosnapper_output_folder": self.output_var.get().strip(),
            "videosnapper_rows": self.rows_var.get(),
            "videosnapper_cols": self.cols_var.get(),
            "videosnapper_format": self.format_var.get(),
            "videosnapper_accent_color": self.accent_color_var.get().strip(),
            "videosnapper_font_family": self.font_family_var.get(),
            "videosnapper_text_align": self.text_align_var.get(),
            "videosnapper_cover_preset": self.cover_preset_var.get(),
            "videosnapper_overlay": self.overlay_var.get(),
            "videosnapper_overlay_opacity": self.overlay_opacity_var.get(),
            "videosnapper_badge": self.badge_var.get().strip(),
            "videosnapper_frame": self.frame_var.get(),
        })

    def update_status(self, text):
        # Keep the VideoSnapper local status while also reflecting it in the
        # FileLister global status bar, without interfering with DB operations.
        self.root.after(0, lambda: self.status.configure(text=str(text)))
        try:
            self.root.after(0, lambda: self.app.status_var.set(f"VideoSnapper: {text}"))
        except Exception:
            pass
