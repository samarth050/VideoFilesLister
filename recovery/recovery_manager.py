from .recovery_scanner import RecoveryScanner
from .recovery_matcher import RecoveryMatcher
from .recovery_database import RecoveryDatabase

class RecoveryManager:
    def __init__(self, db_path):
        self.scanner = RecoveryScanner()
        self.matcher = RecoveryMatcher()
        self.database = RecoveryDatabase(db_path)
        self.already_present_count = 0

    def run_inventory_and_match(self, old_storage_id, recovery_root,
                                progress_callback=None, cancel_event=None,
                                use_hash=False, new_storage_id=None):
        self.already_present_count = 0
        excluded_paths = self.database.get_applied_recovery_paths(recovery_root)
        inventory = self.scanner.scan(
            recovery_root, progress_callback, cancel_event, excluded_paths
        )
        if cancel_event and cancel_event.is_set():
            return inventory, []
        if use_hash:
            self.scanner.hash_inventory(inventory, progress_callback, cancel_event)
            if cancel_event and cancel_event.is_set():
                return inventory, []
        records = self.database.get_storage_files(old_storage_id)
        match_inventory = inventory
        if new_storage_id and new_storage_id != old_storage_id:
            target_records = self.database.get_storage_files(new_storage_id)
            match_inventory, self.already_present_count = self.matcher.exclude_exact_storage_records(
                inventory, target_records
            )
        matches = self.matcher.match(match_inventory, records)
        return inventory, matches

    def create_recovery_batch(self, old_storage_id, new_storage_id, recovery_root, matches):
        return self.database.create_batch(old_storage_id, new_storage_id, recovery_root, matches)

    def approve_match(self, history_id):
        self.database.set_match_approval(history_id, True)

    def reject_match(self, history_id, reason=None):
        self.database.set_match_approval(history_id, False, reason)

    def apply_batch(self, batch_id):
        return self.database.apply_batch(batch_id)

    def rollback_batch(self, batch_id):
        return self.database.rollback_batch(batch_id)

    def verify_batch(self, batch_id):
        return self.database.verify_batch(batch_id)
