import os
import hashlib
from .models import RecoveredFile

VIDEO_EXTENSIONS = {
    ".mp4", ".mkv", ".avi", ".mov", ".mpg", ".mpeg", ".wmv",
    ".flv", ".webm", ".m4v", ".3gp", ".ts", ".divx", ".vob",
    ".mts", ".m2ts", ".ogv", ".f4v", ".asf", ".rmvb", ".rm"
}

class RecoveryScanner:
    """Read-only scanner. Never inserts or updates FileLister database rows."""

    @staticmethod
    def path_key(path):
        return os.path.normcase(os.path.abspath(os.path.normpath(path)))

    def scan(self, root_folder, progress_callback=None, cancel_event=None,
             excluded_paths=None):
        inventory = []
        excluded = {self.path_key(path) for path in (excluded_paths or ())}
        dvd_roots = set()

        def add_dvd_record(dvd_root):
            dvd_root = os.path.normpath(dvd_root)
            if dvd_root in dvd_roots:
                return
            dvd_roots.add(dvd_root)
            if self.path_key(dvd_root) in excluded:
                return
            try:
                size = sum(
                    os.path.getsize(os.path.join(current_root, filename))
                    for current_root, _, filenames in os.walk(dvd_root)
                    for filename in filenames
                )
            except OSError as exc:
                if progress_callback:
                    progress_callback("scan_error", os.path.basename(dvd_root), str(exc))
                return

            item = RecoveredFile(
                dvd_root,
                os.path.basename(dvd_root),
                "DVD",
                size,
            )
            inventory.append(item)
            if progress_callback:
                progress_callback("scan", len(inventory), item.filename)

        for root, dirs, names in os.walk(root_folder):
            if cancel_event and cancel_event.is_set():
                break
            dirs.sort()

            video_ts_dirs = [directory for directory in dirs
                             if directory.casefold() == "video_ts"]
            for directory in video_ts_dirs:
                add_dvd_record(root)
            # VIDEO_TS contains the individual VOB parts.  The parent folder
            # is the record, so do not descend into it or inventory its files.
            dirs[:] = [directory for directory in dirs
                       if directory not in video_ts_dirs]

            vob_names = [name for name in names
                         if os.path.splitext(name)[1].casefold() == ".vob"]
            if vob_names:
                dvd_root = (os.path.dirname(root)
                            if os.path.basename(root).casefold() == "video_ts"
                            else root)
                add_dvd_record(dvd_root)

            for name in sorted(names):
                ext = os.path.splitext(name)[1].lower()
                if ext not in VIDEO_EXTENSIONS or ext == ".vob":
                    continue
                path = os.path.join(root, name)
                if self.path_key(path) in excluded:
                    continue
                try:
                    size = os.path.getsize(path)
                    if not os.path.isfile(path):
                        continue
                    item = RecoveredFile(path, name, ext, size)
                    inventory.append(item)
                except OSError as exc:
                    if progress_callback:
                        progress_callback("scan_error", name, str(exc))
                if progress_callback:
                    progress_callback("scan", len(inventory), name)
        return inventory

    @staticmethod
    def calculate_sha256(path, chunk_size=4 * 1024 * 1024, cancel_event=None):
        digest = hashlib.sha256()
        with open(path, "rb") as stream:
            while True:
                if cancel_event and cancel_event.is_set():
                    raise InterruptedError("Hash calculation cancelled")
                chunk = stream.read(chunk_size)
                if not chunk:
                    break
                digest.update(chunk)
        return digest.hexdigest()

    def hash_inventory(self, inventory, progress_callback=None, cancel_event=None):
        total = len(inventory)
        for index, item in enumerate(inventory, 1):
            if cancel_event and cancel_event.is_set():
                break
            try:
                item.sha256 = self.calculate_sha256(item.path, cancel_event=cancel_event)
            except InterruptedError:
                break
            except (OSError, PermissionError) as exc:
                item.hash_error = str(exc)
            if progress_callback:
                progress_callback("hash", index, total, item.filename)
        return inventory
