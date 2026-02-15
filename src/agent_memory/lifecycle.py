from __future__ import annotations

from agent_memory.models import Memory, VALID_CATEGORIES
from agent_memory.storage import StorageManager


# Map categories to their long-term file paths
CATEGORY_FILES = {
    "preferences": "long_term/preferences.md",
    "personal_context": "long_term/personal_context.md",
}


class LifecycleManager:
    def __init__(self, storage: StorageManager):
        self._storage = storage

    def promote(self, memory: Memory) -> None:
        file_path = CATEGORY_FILES[memory.category]
        self._storage.append_memory(file_path, memory)
        self._storage.update_manifest()

    def update(self, old_memory: Memory, new_memory: Memory) -> None:
        file_path = CATEGORY_FILES[old_memory.category]
        self._storage.archive_memory(file_path, old_memory)
        self._storage.append_memory(file_path, new_memory)
        self._storage.update_manifest()

    def write_short_term(self, memory: Memory, session_date: str) -> None:
        file_path = f"short_term/session_{session_date}.md"
        self._storage.append_memory(file_path, memory)
