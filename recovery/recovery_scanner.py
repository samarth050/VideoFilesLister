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
        candidates = []
        for root, dirs, names in os.walk(root_folder):
            if cancel_event and cancel_event.is_set():
                break
            dirs.sort()
            for name in sorted(names):
                ext = os.path.splitext(name)[1].lower()
                if ext not in VIDEO_EXTENSIONS:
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
