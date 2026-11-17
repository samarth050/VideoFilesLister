# Storage Recovery tab integration — FileListerModular

This update is based on `LatestCode(3).zip`.

## What is integrated

A new **Storage Recovery** tab is registered in the existing `ttk.Notebook`.
The recovery implementation is isolated in `recovery/` and `ui/recovery_tab.py`.

Phase 1 is intentionally read-only with respect to the existing catalogue:
- Scans a selected recovered-files folder recursively.
- Inventories common video formats.
- Calculates SHA-256 hashes in a worker thread.
- Reads original records from `Files` for the selected damaged Storage ID.
- Proposes matches using unique SHA-256, exact filename+size, and normalised filename+size.
- Displays review/unmatched results and exports them to CSV.
- Does NOT insert, update, or delete rows in `Files` or `MovieDetails`.
- Does NOT change the normal scanner, Files List, Gallery, duplicate analyser, or VideoSnapper.

## Integration points in app.py

1. Add `from ui.recovery_tab import RecoveryTab` beside the other internal imports.
2. Create `recovery_tab = ttk.Frame(self.notebook, style="Main.TFrame")`.
3. Add `(recovery_tab, "Storage Recovery", "folder.png")` to `tab_defs`.
4. Instantiate `self.recovery_tab = RecoveryTab(self, recovery_tab)` after the other tab setup calls.

These changes are already made in the supplied `app.py`.

## Files added

- `recovery/models.py`: inventory and match data structures.
- `recovery/recovery_scanner.py`: read-only file enumeration and SHA-256.
- `recovery/recovery_matcher.py`: candidate matching; no database writes.
- `recovery/recovery_database.py`: read-only access to existing `Files` rows.
- `recovery/recovery_manager.py`: coordinates scan and matching.
- `ui/recovery_tab.py`: Tkinter tab, worker thread, progress, result table and CSV export.
- `tests/test_recovery_module.py`: focused tests.

## How to test in VS Code

1. Extract the ZIP into a NEW test folder. Do not overwrite the working application.
2. Open that folder in VS Code.
3. Activate the same Python virtual environment used by FileLister.
4. Install the project's existing dependencies if the environment is new.
5. Run:
   `python -m compileall -q .`
6. Run the focused recovery tests:
   `python -m pytest -q tests/test_recovery_module.py`
7. Start FileLister using the usual command (`python main.py`).
8. Open **Storage Recovery**.
9. Select the damaged Storage ID (for example `DISK01`).
10. Enter a label for the new storage (for example `DISK05`).
11. Browse to the recovered root folder and click **Scan & Match**.
12. Review results and use **Export Results CSV**.

## Database schema compatibility

The module reads the current schema:

`Files(id, file_name, extension, size_bytes, storage_id, full_path, creation_date, year, category, added_on, file_hash)`

Important: FileLister stores the filename stem in `file_name` and stores the extension separately in `extension`. Matching correctly reconstructs the full filename for comparison.

`MovieDetails` and `Categories` are not modified.

## Matching policy

- SHA-256: only auto-classified as `HASH_MATCH` if exactly one unused database row matches.
- Exact filename + size: `REVIEW_REQUIRED`; confirm before any future write operation.
- Normalised filename + size: `REVIEW_REQUIRED`.
- Multiple/ambiguous candidates: `MANUAL_REVIEW`.
- No candidate: `UNMATCHED`.

Filename and size are not proof of content identity. The current UI therefore does not apply changes automatically.

## Phase 2: database reconciliation and recovery history

Phase 2 adds `RecoveryBatches` and `RecoveryMatchHistory`. A scan creates a batch for all safe database matches; each match can be individually approved or rejected. Applying approved matches:

- checks the `(file_name, size_bytes)` uniqueness constraint before changing anything;
- updates existing `Files` rows by `id` in one transaction;
- retains `Files.id`, so related `MovieDetails` rows remain attached;
- stores original filename, extension, size, storage ID, path, and hash alongside proposed values.

The UI supports applying approved matches, rolling an applied batch back, and verifying both the live `Files` values and recovered files on disk. A failed apply or rollback is rolled back as a whole. The recovery tables are created idempotently by `init_db` and by the recovery database adapter for existing databases.

## Test results

- `compileall`: passed.
- Focused recovery tests: 3 passed.
- Full existing suite: 32 passed, 1 failed. The failing test is
  `tests/test_fetch_metadata_persistence.py::test_single_imdb_cover_queues_cover2_generation_for_available_video`.
  It fails on the unmodified baseline ZIP too: its test lambda does not accept
  the `use_default_grid` keyword argument passed by existing `app.py`.
  No recovery code is involved in that failure.
