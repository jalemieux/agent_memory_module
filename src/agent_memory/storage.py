from __future__ import annotations

from pathlib import Path

EMPTY_MANIFEST = """# Memory Manifest

## Long-Term Memories
| File | Category | Description | Entries | Updated |
|------|----------|-------------|---------|---------|

## Short-Term Memories
| File | Session | Entries | Expires |
|------|---------|---------|---------|
"""


class StorageManager:
    def __init__(self, storage_path: str):
        self._base = Path(storage_path)

    def initialize(self) -> None:
        self._base.mkdir(parents=True, exist_ok=True)
        (self._base / "short_term").mkdir(exist_ok=True)
        (self._base / "long_term").mkdir(exist_ok=True)
        (self._base / "archive").mkdir(exist_ok=True)

        manifest_path = self._base / "manifest.md"
        if not manifest_path.exists():
            manifest_path.write_text(EMPTY_MANIFEST)

    def read_manifest(self) -> str:
        return (self._base / "manifest.md").read_text()
