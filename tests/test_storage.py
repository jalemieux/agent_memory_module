from pathlib import Path

from agent_memory.storage import StorageManager


class TestStorageInit:
    def test_initialize_creates_directory_structure(self, storage_path):
        sm = StorageManager(storage_path)
        sm.initialize()

        base = Path(storage_path)
        assert base.exists()
        assert (base / "short_term").is_dir()
        assert (base / "long_term").is_dir()
        assert (base / "archive").is_dir()
        assert (base / "manifest.md").is_file()

    def test_initialize_creates_empty_manifest(self, storage_path):
        sm = StorageManager(storage_path)
        sm.initialize()

        manifest = sm.read_manifest()
        assert "# Memory Manifest" in manifest
        assert "## Long-Term Memories" in manifest
        assert "## Short-Term Memories" in manifest

    def test_initialize_is_idempotent(self, storage_path):
        sm = StorageManager(storage_path)
        sm.initialize()
        sm.initialize()  # should not raise or corrupt

        manifest = sm.read_manifest()
        assert "# Memory Manifest" in manifest

    def test_read_manifest_returns_string(self, storage_path):
        sm = StorageManager(storage_path)
        sm.initialize()

        result = sm.read_manifest()
        assert isinstance(result, str)
