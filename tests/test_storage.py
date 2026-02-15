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


from datetime import datetime, timezone

from agent_memory.models import Memory


class TestStorageReadWrite:
    def test_write_and_read_memory_file(self, storage_path):
        sm = StorageManager(storage_path)
        sm.initialize()

        memory = Memory(
            id="abc123",
            content="User prefers email for reports",
            category="preferences",
            significance="high",
            created=datetime(2026, 2, 14, 10, 30, tzinfo=timezone.utc),
            source="User explicitly stated",
        )
        sm.write_memory("long_term/preferences.md", [memory])

        entries = sm.read_memories("long_term/preferences.md")
        assert len(entries) == 1
        assert entries[0].id == "abc123"
        assert entries[0].content == "User prefers email for reports"
        assert entries[0].category == "preferences"

    def test_write_multiple_entries_to_same_file(self, storage_path):
        sm = StorageManager(storage_path)
        sm.initialize()

        m1 = Memory(
            id="a1",
            content="Prefers dark mode",
            category="preferences",
            significance="medium",
            created=datetime(2026, 2, 14, tzinfo=timezone.utc),
            source="Inferred from conversation",
        )
        m2 = Memory(
            id="a2",
            content="Prefers concise answers",
            category="preferences",
            significance="high",
            created=datetime(2026, 2, 14, tzinfo=timezone.utc),
            source="User explicitly stated",
        )
        sm.write_memory("long_term/preferences.md", [m1, m2])

        entries = sm.read_memories("long_term/preferences.md")
        assert len(entries) == 2

    def test_append_memory_to_existing_file(self, storage_path):
        sm = StorageManager(storage_path)
        sm.initialize()

        m1 = Memory(
            id="a1",
            content="First entry",
            category="preferences",
            significance="low",
            created=datetime(2026, 2, 14, tzinfo=timezone.utc),
            source="test",
        )
        sm.write_memory("long_term/preferences.md", [m1])

        m2 = Memory(
            id="a2",
            content="Second entry",
            category="preferences",
            significance="low",
            created=datetime(2026, 2, 14, tzinfo=timezone.utc),
            source="test",
        )
        sm.append_memory("long_term/preferences.md", m2)

        entries = sm.read_memories("long_term/preferences.md")
        assert len(entries) == 2
        assert entries[1].id == "a2"

    def test_read_nonexistent_file_returns_empty_list(self, storage_path):
        sm = StorageManager(storage_path)
        sm.initialize()

        entries = sm.read_memories("long_term/nonexistent.md")
        assert entries == []

    def test_read_all_long_term_memories(self, storage_path):
        sm = StorageManager(storage_path)
        sm.initialize()

        m1 = Memory(
            id="a1",
            content="Prefers email",
            category="preferences",
            significance="high",
            created=datetime(2026, 2, 14, tzinfo=timezone.utc),
            source="test",
        )
        m2 = Memory(
            id="b1",
            content="Lives in Denver",
            category="personal_context",
            significance="high",
            created=datetime(2026, 2, 14, tzinfo=timezone.utc),
            source="test",
        )
        sm.write_memory("long_term/preferences.md", [m1])
        sm.write_memory("long_term/personal_context.md", [m2])

        all_memories = sm.read_all_long_term()
        assert len(all_memories) == 2
        ids = {m.id for m in all_memories}
        assert ids == {"a1", "b1"}


class TestManifestUpdate:
    def test_update_manifest_reflects_written_files(self, storage_path):
        sm = StorageManager(storage_path)
        sm.initialize()

        m = Memory(
            id="a1",
            content="Prefers email",
            category="preferences",
            significance="high",
            created=datetime(2026, 2, 14, tzinfo=timezone.utc),
            source="test",
        )
        sm.write_memory("long_term/preferences.md", [m])
        sm.update_manifest()

        manifest = sm.read_manifest()
        assert "preferences.md" in manifest
        assert "preferences" in manifest
        assert "1" in manifest  # entry count

    def test_update_manifest_includes_short_term(self, storage_path):
        sm = StorageManager(storage_path)
        sm.initialize()

        m = Memory(
            id="s1",
            content="Mentioned a deadline Friday",
            category="preferences",
            significance="low",
            created=datetime(2026, 2, 14, tzinfo=timezone.utc),
            source="test",
        )
        sm.write_memory("short_term/session_2026-02-14.md", [m])
        sm.update_manifest()

        manifest = sm.read_manifest()
        assert "session_2026-02-14.md" in manifest


class TestArchival:
    def test_archive_memory_moves_to_archive_dir(self, storage_path):
        sm = StorageManager(storage_path)
        sm.initialize()

        m = Memory(
            id="old1",
            content="Lives in Portland",
            category="personal_context",
            significance="high",
            created=datetime(2026, 1, 1, tzinfo=timezone.utc),
            source="test",
        )
        sm.write_memory("long_term/personal_context.md", [m])
        sm.archive_memory("long_term/personal_context.md", m)

        # Entry removed from long-term file
        remaining = sm.read_memories("long_term/personal_context.md")
        assert len(remaining) == 0

        # Entry exists in archive
        archived = sm.read_memories("archive/personal_context.md")
        assert len(archived) == 1
        assert archived[0].id == "old1"
