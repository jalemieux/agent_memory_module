from datetime import datetime, timezone

from agent_memory.lifecycle import LifecycleManager
from agent_memory.models import Memory, MemoryAction
from agent_memory.storage import StorageManager


class TestPromotion:
    def test_promote_writes_to_long_term(self, storage_path):
        sm = StorageManager(storage_path)
        sm.initialize()
        lm = LifecycleManager(sm)

        memory = Memory(
            id="a1",
            content="Prefers email for reports",
            category="preferences",
            significance="high",
            created=datetime(2026, 2, 14, tzinfo=timezone.utc),
            source="User explicitly stated",
        )
        lm.promote(memory)

        entries = sm.read_memories("long_term/preferences.md")
        assert len(entries) == 1
        assert entries[0].id == "a1"

    def test_promote_updates_manifest(self, storage_path):
        sm = StorageManager(storage_path)
        sm.initialize()
        lm = LifecycleManager(sm)

        memory = Memory(
            id="a1",
            content="Prefers email",
            category="preferences",
            significance="high",
            created=datetime(2026, 2, 14, tzinfo=timezone.utc),
            source="test",
        )
        lm.promote(memory)

        manifest = sm.read_manifest()
        assert "preferences.md" in manifest


class TestUpdate:
    def test_update_archives_old_and_writes_new(self, storage_path):
        sm = StorageManager(storage_path)
        sm.initialize()

        old = Memory(
            id="old1",
            content="Lives in Portland",
            category="personal_context",
            significance="high",
            created=datetime(2026, 1, 1, tzinfo=timezone.utc),
            source="test",
        )
        sm.write_memory("long_term/personal_context.md", [old])

        lm = LifecycleManager(sm)
        new = Memory(
            id="new1",
            content="Lives in Denver",
            category="personal_context",
            significance="high",
            created=datetime(2026, 2, 14, tzinfo=timezone.utc),
            source="User corrected",
            supersedes="old1",
        )
        lm.update(old_memory=old, new_memory=new)

        # New entry in long-term
        current = sm.read_memories("long_term/personal_context.md")
        assert len(current) == 1
        assert current[0].id == "new1"

        # Old entry in archive
        archived = sm.read_memories("archive/personal_context.md")
        assert len(archived) == 1
        assert archived[0].id == "old1"


class TestShortTermWrite:
    def test_write_short_term_entry(self, storage_path):
        sm = StorageManager(storage_path)
        sm.initialize()
        lm = LifecycleManager(sm)

        memory = Memory(
            id="s1",
            content="Has a deadline Friday",
            category="preferences",
            significance="low",
            created=datetime(2026, 2, 14, tzinfo=timezone.utc),
            source="Inferred",
        )
        lm.write_short_term(memory, session_date="2026-02-14")

        entries = sm.read_memories("short_term/session_2026-02-14.md")
        assert len(entries) == 1
        assert entries[0].id == "s1"
