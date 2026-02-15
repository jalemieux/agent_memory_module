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
