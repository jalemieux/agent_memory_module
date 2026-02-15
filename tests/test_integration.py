import json
from datetime import datetime, timezone

from agent_memory.module import MemoryModule
from agent_memory.models import Memory


class TestFullRoundTrip:
    def test_ingest_then_search(
        self, storage_path, mock_confirmation_callback
    ):
        """Ingest a conversation, then search for the stored memory."""
        llm_responses = []

        def llm_client(prompt: str) -> str:
            return llm_responses.pop(0)

        # Response for ingest: extract one high-significance memory
        llm_responses.append(json.dumps([
            {
                "content": "User prefers all reports delivered via email",
                "category": "preferences",
                "significance": "high",
                "source": "User explicitly stated",
                "contradicts_memory_id": None,
            }
        ]))

        module = MemoryModule(
            storage_path=storage_path,
            llm_client=llm_client,
            confirmation_callback=mock_confirmation_callback,
        )

        # Ingest
        result = module.ingest([
            {"role": "user", "content": "Always send me reports by email, not in chat"},
            {"role": "assistant", "content": "Got it, I'll email all reports to you."},
        ])
        assert result.promoted_count == 1

        # Response for search: return the memory ID
        # We need to find the ID that was generated
        long_term = module._storage.read_all_long_term()
        assert len(long_term) == 1
        memory_id = long_term[0].id

        llm_responses.append(json.dumps([memory_id]))

        # Search
        results = module.search("how does user want reports?")
        assert len(results) == 1
        assert "email" in results[0].content

    def test_ingest_contradiction_updates_memory(
        self, storage_path, mock_confirmation_callback
    ):
        """Existing memory gets updated when contradicted."""
        llm_responses = []

        def llm_client(prompt: str) -> str:
            return llm_responses.pop(0)

        module = MemoryModule(
            storage_path=storage_path,
            llm_client=llm_client,
            confirmation_callback=mock_confirmation_callback,
        )

        # Seed an existing memory
        old = Memory(
            id="loc1",
            content="Lives in Portland",
            category="personal_context",
            significance="high",
            created=datetime(2026, 1, 1, tzinfo=timezone.utc),
            source="Previous conversation",
        )
        module._storage.write_memory("long_term/personal_context.md", [old])
        module._storage.update_manifest()

        # Ingest with contradiction
        llm_responses.append(json.dumps([
            {
                "content": "Lives in Denver",
                "category": "personal_context",
                "significance": "high",
                "source": "User explicitly stated",
                "contradicts_memory_id": "loc1",
            }
        ]))

        result = module.ingest([
            {"role": "user", "content": "I moved to Denver last month"},
        ])
        assert result.updated_count == 1

        # Verify current state
        current = module._storage.read_memories("long_term/personal_context.md")
        assert len(current) == 1
        assert "Denver" in current[0].content
        assert current[0].supersedes == "loc1"

        # Verify old memory archived
        archived = module._storage.read_memories("archive/personal_context.md")
        assert len(archived) == 1
        assert archived[0].id == "loc1"

    def test_declined_promotion_does_not_pollute_long_term(self, storage_path):
        """When user declines, nothing reaches long-term storage."""
        llm_responses = []

        def llm_client(prompt: str) -> str:
            return llm_responses.pop(0)

        def decline_all(action) -> bool:
            return False

        module = MemoryModule(
            storage_path=storage_path,
            llm_client=llm_client,
            confirmation_callback=decline_all,
        )

        llm_responses.append(json.dumps([
            {
                "content": "Works at Acme Corp",
                "category": "personal_context",
                "significance": "high",
                "source": "User explicitly stated",
                "contradicts_memory_id": None,
            }
        ]))

        result = module.ingest([
            {"role": "user", "content": "I work at Acme Corp"},
        ])

        assert result.promoted_count == 0
        assert module._storage.read_all_long_term() == []
