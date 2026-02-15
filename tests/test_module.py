import json
from datetime import datetime, timezone

from agent_memory.module import MemoryModule
from agent_memory.models import Memory


class TestModuleInit:
    def test_init_creates_storage_structure(
        self, storage_path, mock_llm_client, mock_confirmation_callback
    ):
        module = MemoryModule(
            storage_path=storage_path,
            llm_client=mock_llm_client,
            confirmation_callback=mock_confirmation_callback,
        )
        from pathlib import Path

        base = Path(storage_path)
        assert base.exists()
        assert (base / "manifest.md").is_file()


class TestModuleSearch:
    def test_search_returns_matching_memories(
        self, storage_path, mock_llm_client, mock_confirmation_callback
    ):
        module = MemoryModule(
            storage_path=storage_path,
            llm_client=mock_llm_client,
            confirmation_callback=mock_confirmation_callback,
        )

        # Seed a long-term memory
        m = Memory(
            id="a1",
            content="User prefers email for reports",
            category="preferences",
            significance="high",
            created=datetime(2026, 2, 14, tzinfo=timezone.utc),
            source="test",
        )
        module._storage.write_memory("long_term/preferences.md", [m])
        module._storage.update_manifest()

        # LLM returns the matching ID
        mock_llm_client.responses.append(json.dumps(["a1"]))

        results = module.search("email preferences")
        assert len(results) == 1
        assert results[0].id == "a1"

    def test_search_returns_empty_for_no_matches(
        self, storage_path, mock_llm_client, mock_confirmation_callback
    ):
        module = MemoryModule(
            storage_path=storage_path,
            llm_client=mock_llm_client,
            confirmation_callback=mock_confirmation_callback,
        )

        mock_llm_client.responses.append("[]")

        results = module.search("something irrelevant")
        assert results == []

    def test_search_calls_llm_with_manifest_and_entries(
        self, storage_path, mock_confirmation_callback
    ):
        prompts_received = []

        def tracking_llm(prompt: str) -> str:
            prompts_received.append(prompt)
            return "[]"

        module = MemoryModule(
            storage_path=storage_path,
            llm_client=tracking_llm,
            confirmation_callback=mock_confirmation_callback,
        )

        m = Memory(
            id="a1",
            content="Prefers dark mode",
            category="preferences",
            significance="medium",
            created=datetime(2026, 2, 14, tzinfo=timezone.utc),
            source="test",
        )
        module._storage.write_memory("long_term/preferences.md", [m])
        module._storage.update_manifest()

        module.search("dark mode")
        assert len(prompts_received) == 1
        assert "dark mode" in prompts_received[0]
        assert "Prefers dark mode" in prompts_received[0]


from agent_memory.models import MemoryAction


class TestModuleIngest:
    def test_ingest_stores_low_significance_as_short_term(
        self, storage_path, mock_llm_client, mock_confirmation_callback
    ):
        module = MemoryModule(
            storage_path=storage_path,
            llm_client=mock_llm_client,
            confirmation_callback=mock_confirmation_callback,
        )

        mock_llm_client.responses.append(json.dumps([
            {
                "content": "Has a meeting Friday",
                "category": "personal_context",
                "significance": "low",
                "source": "Inferred from conversation",
                "contradicts_memory_id": None,
            }
        ]))

        conversation = [
            {"role": "user", "content": "I have a meeting Friday"},
        ]
        result = module.ingest(conversation)

        assert result.short_term_count == 1
        assert result.promoted_count == 0
        assert len(mock_confirmation_callback.calls) == 0

    def test_ingest_high_significance_triggers_confirmation(
        self, storage_path, mock_llm_client, mock_confirmation_callback
    ):
        module = MemoryModule(
            storage_path=storage_path,
            llm_client=mock_llm_client,
            confirmation_callback=mock_confirmation_callback,
        )

        mock_llm_client.responses.append(json.dumps([
            {
                "content": "User just moved to Denver",
                "category": "personal_context",
                "significance": "high",
                "source": "User explicitly stated",
                "contradicts_memory_id": None,
            }
        ]))

        conversation = [
            {"role": "user", "content": "I just moved to Denver"},
        ]
        result = module.ingest(conversation)

        assert len(mock_confirmation_callback.calls) == 1
        action = mock_confirmation_callback.calls[0]
        assert action.type == "promote"
        assert "Denver" in action.memory.content

    def test_ingest_promoted_memory_written_to_long_term(
        self, storage_path, mock_llm_client, mock_confirmation_callback
    ):
        module = MemoryModule(
            storage_path=storage_path,
            llm_client=mock_llm_client,
            confirmation_callback=mock_confirmation_callback,
        )

        mock_llm_client.responses.append(json.dumps([
            {
                "content": "Prefers concise answers",
                "category": "preferences",
                "significance": "high",
                "source": "User explicitly stated",
                "contradicts_memory_id": None,
            }
        ]))

        result = module.ingest([{"role": "user", "content": "Keep it brief please"}])

        entries = module._storage.read_memories("long_term/preferences.md")
        assert len(entries) == 1
        assert "concise" in entries[0].content

    def test_ingest_declined_promotion_stays_short_term(
        self, storage_path, mock_llm_client
    ):
        decline_calls = []

        def decline_callback(action) -> bool:
            decline_calls.append(action)
            return False

        module = MemoryModule(
            storage_path=storage_path,
            llm_client=mock_llm_client,
            confirmation_callback=decline_callback,
        )

        mock_llm_client.responses.append(json.dumps([
            {
                "content": "Works at Acme Corp",
                "category": "personal_context",
                "significance": "high",
                "source": "User explicitly stated",
                "contradicts_memory_id": None,
            }
        ]))

        result = module.ingest([{"role": "user", "content": "I work at Acme Corp"}])

        assert result.promoted_count == 0
        long_term = module._storage.read_all_long_term()
        assert len(long_term) == 0

    def test_ingest_contradiction_triggers_update_confirmation(
        self, storage_path, mock_llm_client, mock_confirmation_callback
    ):
        module = MemoryModule(
            storage_path=storage_path,
            llm_client=mock_llm_client,
            confirmation_callback=mock_confirmation_callback,
        )

        # Seed existing memory
        from datetime import datetime, timezone

        old = Memory(
            id="old1",
            content="Lives in Portland",
            category="personal_context",
            significance="high",
            created=datetime(2026, 1, 1, tzinfo=timezone.utc),
            source="test",
        )
        module._storage.write_memory("long_term/personal_context.md", [old])
        module._storage.update_manifest()

        mock_llm_client.responses.append(json.dumps([
            {
                "content": "Lives in Denver",
                "category": "personal_context",
                "significance": "high",
                "source": "User explicitly stated",
                "contradicts_memory_id": "old1",
            }
        ]))

        result = module.ingest([
            {"role": "user", "content": "I moved to Denver last month"},
        ])

        assert len(mock_confirmation_callback.calls) == 1
        action = mock_confirmation_callback.calls[0]
        assert action.type == "update"
        assert action.old_memory.id == "old1"
        assert "Denver" in action.memory.content

    def test_ingest_returns_result_summary(
        self, storage_path, mock_llm_client, mock_confirmation_callback
    ):
        module = MemoryModule(
            storage_path=storage_path,
            llm_client=mock_llm_client,
            confirmation_callback=mock_confirmation_callback,
        )

        mock_llm_client.responses.append(json.dumps([
            {
                "content": "Prefers dark mode",
                "category": "preferences",
                "significance": "high",
                "source": "User explicitly stated",
                "contradicts_memory_id": None,
            },
            {
                "content": "Mentioned a deadline",
                "category": "preferences",
                "significance": "low",
                "source": "Inferred from conversation",
                "contradicts_memory_id": None,
            },
        ]))

        result = module.ingest([{"role": "user", "content": "test"}])

        assert result.short_term_count == 2  # all go to short-term
        assert result.promoted_count == 1     # one was high and confirmed
        assert result.updated_count == 0
