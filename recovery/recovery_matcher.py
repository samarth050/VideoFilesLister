import os
import re
from collections import defaultdict
from .models import RecoveryMatch

def normalize_filename(filename):
    stem = os.path.splitext(os.path.basename(filename))[0].casefold()
    stem = re.sub(r'\b(recovered|recovery|copy|duplicate)\b', ' ', stem)
    # Years may be encoded as a dotted suffix or in parentheses.  Remove only
    # four-digit years so meaningful numeric title parts such as "Agent 77"
    # remain part of the match key.
    stem = re.sub(r'(?:19|20)\d{2}', ' ', stem)
    stem = re.sub(r'\(\s*\d+\s*\)|\[\s*\d+\s*\]', ' ', stem)
    return re.sub(r'[^a-z0-9]+', '', stem)

class RecoveryMatcher:
    """Creates proposals only; never writes to SQLite."""

    @staticmethod
    def _match_name_for_record(record):
        # DVD records are folder-backed pseudo-files.  FileLister stores the
        # folder name in file_name and "DVD" in extension, while the recovery
        # scanner exposes the same two logical fields.
        if str(record.get("extension") or "").casefold() == "dvd":
            return str(record.get("file_name") or "")
        return RecoveryMatcher._db_filename(record)

    @staticmethod
    def _match_name_for_item(item):
        return item.filename

    def exclude_exact_storage_records(self, recovered_files, database_records):
        """Remove recovered files already represented by the target storage.

        A recovered file is considered an exact existing record when its
        filename and size match a target-storage row.  When both sides have a
        hash, the hash must also match.  Matching is one-to-one so duplicate
        files cannot all be suppressed by a single database row.
        """
        by_name_size = defaultdict(list)
        for row in database_records:
            record = self._as_dict(row)
            key = (self._match_name_for_record(record).casefold(),
                   int(record.get("size_bytes") or 0))
            by_name_size[key].append(record)

        remaining = []
        already_present = 0
        for item in recovered_files:
            key = (self._match_name_for_item(item).casefold(), item.size_bytes)
            candidates = by_name_size.get(key, [])
            matching_index = next(
                (
                    index for index, record in enumerate(candidates)
                    if not record.get("file_hash") or not item.sha256
                    or str(record["file_hash"]).casefold() == item.sha256.casefold()
                ),
                None,
            )
            if matching_index is None:
                remaining.append(item)
            else:
                candidates.pop(matching_index)
                already_present += 1
        return remaining, already_present

    def match(self, recovered_files, database_records):
        # DB record tuple/dict keys: id,file_name,extension,size_bytes,storage_id,full_path,file_hash
        by_hash = defaultdict(list)
        by_name_size = defaultdict(list)
        by_norm_size = defaultdict(list)
        for row in database_records:
            rec = self._as_dict(row)
            if rec.get("file_hash"):
                by_hash[str(rec["file_hash"]).lower()].append(rec)
            db_fullname = self._db_filename(rec)
            match_name = self._match_name_for_record(rec)
            key = (match_name.casefold(), int(rec.get("size_bytes") or 0))
            by_name_size[key].append(rec)
            norm_key = (normalize_filename(match_name), int(rec.get("size_bytes") or 0))
            if norm_key[0]:
                by_norm_size[norm_key].append(rec)

        results = []
        used_db_ids = set()
        for item in recovered_files:
            candidates = []
            if item.sha256:
                candidates = by_hash.get(item.sha256.lower(), [])
                candidates = [r for r in candidates if r["id"] not in used_db_ids]
                if len(candidates) == 1:
                    r = candidates[0]
                    used_db_ids.add(r["id"])
                    results.append(RecoveryMatch(item, r["id"], r["file_name"], r["full_path"],
                                                 "SHA256", 1.0, "HASH_MATCH", "Unique exact content hash"))
                    continue
                if len(candidates) > 1:
                    results.append(RecoveryMatch(item, None, None, None, "SHA256", 1.0,
                                                 "MANUAL_REVIEW", "Hash matches multiple database records"))
                    continue

            key = (self._match_name_for_item(item).casefold(), item.size_bytes)
            candidates = [r for r in by_name_size.get(key, []) if r["id"] not in used_db_ids]
            if len(candidates) == 1:
                r = candidates[0]
                used_db_ids.add(r["id"])
                results.append(RecoveryMatch(item, r["id"], self._db_filename(r), r["full_path"],
                                             "FILENAME_SIZE", 0.90, "REVIEW_REQUIRED",
                                             "Exact filename and size; confirm before applying"))
                continue
            norm_key = (normalize_filename(self._match_name_for_item(item)), item.size_bytes)
            candidates = [r for r in by_norm_size.get(norm_key, []) if r["id"] not in used_db_ids]
            if len(candidates) == 1 and norm_key[0]:
                r = candidates[0]
                results.append(RecoveryMatch(item, r["id"], self._db_filename(r), r["full_path"],
                                             "NORMALIZED_NAME_SIZE", 0.75, "REVIEW_REQUIRED",
                                             "Normalised filename and size; manual confirmation required"))
            elif len(candidates) > 1:
                results.append(RecoveryMatch(item, None, None, None, "NORMALIZED_NAME_SIZE",
                                             0.5, "MANUAL_REVIEW", "Multiple possible database records"))
            else:
                results.append(RecoveryMatch(item, None, None, None, "NONE", 0.0, "UNMATCHED",
                                             "No safe candidate found"))
        return results

    @staticmethod
    def _db_filename(record):
        name = str(record.get("file_name") or "")
        extension = str(record.get("extension") or "")
        if extension and not extension.startswith("."):
            extension = "." + extension
        # FileLister stores the filename stem in file_name and extension separately.
        return name + extension

    @staticmethod
    def _as_dict(row):
        if isinstance(row, dict):
            return row
        keys = ("id","file_name","extension","size_bytes","storage_id","full_path","file_hash")
        return dict(zip(keys, row))
