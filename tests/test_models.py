from datetime import datetime, timezone

from agent_memory.models import Memory, MemoryAction


class TestMemory:
    def test_create_memory(self):
        m = Memory(
            id="abc123",
            content="User prefers email for reports",
            category="preferences",
            significance="high",
            created=datetime(2026, 2, 14, tzinfo=timezone.utc),
            source="User explicitly stated",
        )
        assert m.id == "abc123"
        assert m.category == "preferences"
        assert m.significance == "high"
        assert m.supersedes is None

    def test_memory_with_supersedes(self):
        m = Memory(
            id="def456",
            content="User moved to Denver",
            category="personal_context",
            significance="high",
            created=datetime(2026, 2, 14, tzinfo=timezone.utc),
            source="User mentioned in conversation",
            supersedes="old789",
        )
        assert m.supersedes == "old789"

    def test_invalid_significance_rejected(self):
        import pytest
        with pytest.raises(ValueError):
            Memory(
                id="x",
                content="x",
                category="preferences",
                significance="critical",
                created=datetime(2026, 2, 14, tzinfo=timezone.utc),
                source="x",
            )

    def test_invalid_category_rejected(self):
        import pytest
        with pytest.raises(ValueError):
            Memory(
                id="x",
                content="x",
                category="hobbies",
                significance="low",
                created=datetime(2026, 2, 14, tzinfo=timezone.utc),
                source="x",
            )


class TestMemoryAction:
    def test_create_promote_action(self):
        m = Memory(
            id="abc123",
            content="Prefers dark mode",
            category="preferences",
            significance="high",
            created=datetime(2026, 2, 14, tzinfo=timezone.utc),
            source="Stated in conversation",
        )
        action = MemoryAction(
            type="promote",
            memory=m,
            reason="User explicitly stated a persistent preference",
        )
        assert action.type == "promote"
        assert action.old_memory is None

    def test_create_update_action_with_old_memory(self):
        old = Memory(
            id="old1",
            content="Lives in Portland",
            category="personal_context",
            significance="high",
            created=datetime(2026, 1, 1, tzinfo=timezone.utc),
            source="Previous conversation",
        )
        new = Memory(
            id="new1",
            content="Lives in Denver",
            category="personal_context",
            significance="high",
            created=datetime(2026, 2, 14, tzinfo=timezone.utc),
            source="User corrected previous info",
            supersedes="old1",
        )
        action = MemoryAction(
            type="update",
            memory=new,
            reason="User relocated from Portland to Denver",
            old_memory=old,
        )
        assert action.type == "update"
        assert action.old_memory.id == "old1"

    def test_invalid_action_type_rejected(self):
        import pytest
        m = Memory(
            id="x",
            content="x",
            category="preferences",
            significance="low",
            created=datetime(2026, 2, 14, tzinfo=timezone.utc),
            source="x",
        )
        with pytest.raises(ValueError):
            MemoryAction(type="archive", memory=m, reason="test")
