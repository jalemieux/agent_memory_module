"""
End-to-end tests that simulate realistic multi-session usage.

These tests use a deterministic mock LLM but verify the complete pipeline:
initialization, ingestion, file system state, manifest correctness,
search retrieval, contradiction handling, archival, and cross-session persistence.
"""

import json
from datetime import datetime, timezone
from pathlib import Path

from agent_memory.module import MemoryModule
from agent_memory.models import Memory


def make_extract_response(*facts):
    """Helper to build a valid LLM extract response."""
    return json.dumps([
        {
            "content": f["content"],
            "category": f["category"],
            "significance": f["significance"],
            "source": f.get("source", "User explicitly stated"),
            "contradicts_memory_id": f.get("contradicts", None),
        }
        for f in facts
    ])


def make_search_response(*ids):
    """Helper to build a valid LLM search response."""
    return json.dumps(list(ids))


class TestEndToEnd:
    """
    Simulates a user across multiple sessions:

    Session 1: User shares preferences and personal context
    Session 2: User contradicts an earlier memory (moved cities)
    Session 3: Search for memories across all sessions
    """

    def test_multi_session_lifecycle(self, storage_path):
        llm_calls = []
        llm_responses = []

        def llm_client(prompt: str) -> str:
            llm_calls.append(prompt)
            return llm_responses.pop(0)

        approved_actions = []

        def confirm_all(action) -> bool:
            approved_actions.append(action)
            return True

        base = Path(storage_path)

        # ── Session 1: Initial preferences and context ──────────────

        llm_responses.append(make_extract_response(
            {"content": "Prefers concise answers", "category": "preferences", "significance": "high"},
            {"content": "Uses VS Code as primary editor", "category": "preferences", "significance": "medium"},
            {"content": "Lives in Portland, Oregon", "category": "personal_context", "significance": "high"},
            {"content": "Has a meeting with Sarah on Friday", "category": "personal_context", "significance": "low"},
        ))

        module = MemoryModule(
            storage_path=storage_path,
            llm_client=llm_client,
            confirmation_callback=confirm_all,
        )

        result = module.ingest([
            {"role": "user", "content": "I like short, concise answers. I use VS Code for everything."},
            {"role": "assistant", "content": "Got it — concise answers, VS Code user."},
            {"role": "user", "content": "I live in Portland, Oregon. I have a meeting with Sarah on Friday."},
            {"role": "assistant", "content": "Noted!"},
        ])

        # Verify ingest counts
        assert result.short_term_count == 4, f"Expected 4 short-term, got {result.short_term_count}"
        assert result.promoted_count == 2, f"Expected 2 promoted (concise + Portland), got {result.promoted_count}"
        assert result.updated_count == 0

        # Verify confirmation callback was called for high-significance items only
        assert len(approved_actions) == 2
        assert all(a.type == "promote" for a in approved_actions)
        promoted_contents = {a.memory.content for a in approved_actions}
        assert "Prefers concise answers" in promoted_contents
        assert "Lives in Portland, Oregon" in promoted_contents

        # Verify file system state: directories exist
        assert (base / "short_term").is_dir()
        assert (base / "long_term").is_dir()
        assert (base / "archive").is_dir()
        assert (base / "manifest.md").is_file()

        # Verify long-term files were created with correct content
        prefs = module._storage.read_memories("long_term/preferences.md")
        assert len(prefs) == 1
        assert prefs[0].content == "Prefers concise answers"
        assert prefs[0].category == "preferences"
        assert prefs[0].significance == "high"

        ctx = module._storage.read_memories("long_term/personal_context.md")
        assert len(ctx) == 1
        assert ctx[0].content == "Lives in Portland, Oregon"

        # Verify short-term has all 4 entries
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        short_term = module._storage.read_memories(f"short_term/session_{today}.md")
        assert len(short_term) == 4

        # Verify manifest reflects the state
        manifest = module._storage.read_manifest()
        assert "preferences.md" in manifest
        assert "personal_context.md" in manifest

        # Verify Markdown files are well-formed (can be re-parsed)
        prefs_text = (base / "long_term" / "preferences.md").read_text()
        assert "## Prefers concise answers" in prefs_text
        assert "**id:**" in prefs_text
        assert "**significance:** high" in prefs_text
        assert "---" in prefs_text

        # Save IDs for later
        portland_id = ctx[0].id
        concise_id = prefs[0].id

        # ── Session 2: Contradiction — user moved cities ────────────

        approved_actions.clear()

        llm_responses.append(make_extract_response(
            {
                "content": "Lives in Denver, Colorado",
                "category": "personal_context",
                "significance": "high",
                "contradicts": portland_id,
            },
            {
                "content": "Started a new job at Acme Corp",
                "category": "personal_context",
                "significance": "high",
            },
        ))

        result2 = module.ingest([
            {"role": "user", "content": "I moved to Denver last month for a new job at Acme Corp."},
            {"role": "assistant", "content": "Congratulations on the move and the new job!"},
        ])

        assert result2.short_term_count == 2
        assert result2.updated_count == 1, f"Expected 1 update (Portland->Denver), got {result2.updated_count}"
        assert result2.promoted_count == 1, f"Expected 1 promotion (Acme Corp), got {result2.promoted_count}"

        # Verify confirmation types
        assert len(approved_actions) == 2
        update_action = next(a for a in approved_actions if a.type == "update")
        assert update_action.old_memory.id == portland_id
        assert "Denver" in update_action.memory.content

        promote_action = next(a for a in approved_actions if a.type == "promote")
        assert "Acme Corp" in promote_action.memory.content

        # Verify long-term state: Portland replaced by Denver
        ctx_after = module._storage.read_memories("long_term/personal_context.md")
        ctx_contents = {m.content for m in ctx_after}
        assert "Lives in Denver, Colorado" in ctx_contents
        assert "Started a new job at Acme Corp" in ctx_contents
        assert "Lives in Portland, Oregon" not in ctx_contents

        # Verify Denver entry has supersedes link
        denver = next(m for m in ctx_after if "Denver" in m.content)
        assert denver.supersedes == portland_id

        # Verify Portland archived (not deleted)
        archived = module._storage.read_memories("archive/personal_context.md")
        assert len(archived) == 1
        assert archived[0].id == portland_id
        assert archived[0].content == "Lives in Portland, Oregon"

        # Verify archive file is valid Markdown
        archive_text = (base / "archive" / "personal_context.md").read_text()
        assert "## Lives in Portland, Oregon" in archive_text

        # Verify preferences unchanged
        prefs_after = module._storage.read_memories("long_term/preferences.md")
        assert len(prefs_after) == 1
        assert prefs_after[0].id == concise_id

        # ── Session 3: Search across memories ───────────────────────

        all_lt = module._storage.read_all_long_term()
        all_ids = {m.id for m in all_lt}

        # Search for location
        llm_responses.append(make_search_response(denver.id))

        location_results = module.search("where does the user live?")
        assert len(location_results) == 1
        assert "Denver" in location_results[0].content

        # Verify the search prompt included all long-term memories
        search_prompt = llm_calls[-1]
        assert "Denver" in search_prompt
        assert "Acme Corp" in search_prompt
        assert "concise" in search_prompt.lower()
        # Portland should NOT be in long-term (it's archived)
        # But the prompt contains all long-term memories, so Portland shouldn't appear
        # (it's in archive, not long-term)

        # Search for preferences
        llm_responses.append(make_search_response(concise_id))

        pref_results = module.search("how does the user like responses?")
        assert len(pref_results) == 1
        assert "concise" in pref_results[0].content.lower()

        # Search with no results
        llm_responses.append(make_search_response())

        empty_results = module.search("user's favorite color")
        assert empty_results == []

        # ── Verify final manifest state ─────────────────────────────

        final_manifest = module._storage.read_manifest()
        assert "preferences.md" in final_manifest
        assert "personal_context.md" in final_manifest
        # Preferences should show 1 entry
        assert "| long_term/preferences.md" in final_manifest
        # Personal context should show 2 entries (Denver + Acme)
        assert "| long_term/personal_context.md" in final_manifest

    def test_declined_memories_never_reach_long_term(self, storage_path):
        """When user declines all promotions, long-term stays empty across sessions."""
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

        # Session 1
        llm_responses.append(make_extract_response(
            {"content": "Works at Acme Corp", "category": "personal_context", "significance": "high"},
            {"content": "Prefers dark mode", "category": "preferences", "significance": "high"},
        ))
        r1 = module.ingest([{"role": "user", "content": "I work at Acme Corp and prefer dark mode"}])
        assert r1.short_term_count == 2
        assert r1.promoted_count == 0

        # Session 2
        llm_responses.append(make_extract_response(
            {"content": "Lives in Denver", "category": "personal_context", "significance": "high"},
        ))
        r2 = module.ingest([{"role": "user", "content": "I live in Denver"}])
        assert r2.short_term_count == 1
        assert r2.promoted_count == 0

        # Long-term should be completely empty
        assert module._storage.read_all_long_term() == []
        assert module._storage.read_memories("long_term/preferences.md") == []
        assert module._storage.read_memories("long_term/personal_context.md") == []

        # Short-term should have all 3 entries
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        short_term = module._storage.read_memories(f"short_term/session_{today}.md")
        assert len(short_term) == 3

        # Search should return nothing (no long-term memories)
        llm_responses.append(make_search_response())
        assert module.search("anything") == []

    def test_persistence_across_module_restarts(self, storage_path):
        """Data persists when MemoryModule is re-instantiated with same storage path."""
        llm_responses = []

        def llm_client(prompt: str) -> str:
            return llm_responses.pop(0)

        def confirm_all(action) -> bool:
            return True

        # First instance — ingest
        llm_responses.append(make_extract_response(
            {"content": "Prefers email for reports", "category": "preferences", "significance": "high"},
        ))

        module1 = MemoryModule(
            storage_path=storage_path,
            llm_client=llm_client,
            confirmation_callback=confirm_all,
        )
        module1.ingest([{"role": "user", "content": "Email me all reports"}])

        # Get the memory ID from the first instance
        memories_v1 = module1._storage.read_all_long_term()
        assert len(memories_v1) == 1
        memory_id = memories_v1[0].id

        # Destroy first instance, create second with same storage path
        del module1

        module2 = MemoryModule(
            storage_path=storage_path,
            llm_client=llm_client,
            confirmation_callback=confirm_all,
        )

        # Verify data persisted
        memories_v2 = module2._storage.read_all_long_term()
        assert len(memories_v2) == 1
        assert memories_v2[0].id == memory_id
        assert memories_v2[0].content == "Prefers email for reports"

        # Search should find the persisted memory
        llm_responses.append(make_search_response(memory_id))
        results = module2.search("how does user want reports?")
        assert len(results) == 1
        assert results[0].id == memory_id

    def test_selective_confirmation(self, storage_path):
        """User approves some promotions and declines others."""
        llm_responses = []

        def llm_client(prompt: str) -> str:
            return llm_responses.pop(0)

        def approve_preferences_only(action) -> bool:
            return action.memory.category == "preferences"

        module = MemoryModule(
            storage_path=storage_path,
            llm_client=llm_client,
            confirmation_callback=approve_preferences_only,
        )

        llm_responses.append(make_extract_response(
            {"content": "Prefers dark mode", "category": "preferences", "significance": "high"},
            {"content": "Works at Acme Corp", "category": "personal_context", "significance": "high"},
            {"content": "Likes Python", "category": "preferences", "significance": "high"},
        ))

        result = module.ingest([
            {"role": "user", "content": "I use dark mode, work at Acme, and love Python"},
        ])

        assert result.short_term_count == 3
        assert result.promoted_count == 2  # dark mode + Python approved

        # Only preferences in long-term
        prefs = module._storage.read_memories("long_term/preferences.md")
        assert len(prefs) == 2
        pref_contents = {m.content for m in prefs}
        assert "Prefers dark mode" in pref_contents
        assert "Likes Python" in pref_contents

        # Personal context NOT in long-term (declined)
        ctx = module._storage.read_memories("long_term/personal_context.md")
        assert len(ctx) == 0

    def test_file_content_is_human_readable(self, storage_path):
        """Verify the actual file content is clean, readable Markdown."""
        llm_responses = []

        def llm_client(prompt: str) -> str:
            return llm_responses.pop(0)

        def confirm_all(action) -> bool:
            return True

        module = MemoryModule(
            storage_path=storage_path,
            llm_client=llm_client,
            confirmation_callback=confirm_all,
        )

        llm_responses.append(make_extract_response(
            {"content": "Prefers email for reports", "category": "preferences", "significance": "high"},
            {"content": "Lives in Denver", "category": "personal_context", "significance": "high"},
        ))

        module.ingest([
            {"role": "user", "content": "Email reports to me. I live in Denver."},
        ])

        base = Path(storage_path)

        # Check preferences file structure
        prefs_text = (base / "long_term" / "preferences.md").read_text()
        lines = prefs_text.strip().split("\n")
        assert lines[0].startswith("## "), "Entry should start with ## heading"
        assert any("**id:**" in l for l in lines), "Should have id field"
        assert any("**created:**" in l for l in lines), "Should have created field"
        assert any("**significance:** high" in l for l in lines), "Should have significance"
        assert any("**source:**" in l for l in lines), "Should have source field"
        assert any("**content:** Prefers email for reports" in l for l in lines)
        assert any("**supersedes:** (none)" in l for l in lines)
        assert "---" in prefs_text, "Entries should be separated by ---"

        # Check manifest structure
        manifest_text = (base / "manifest.md").read_text()
        assert manifest_text.startswith("# Memory Manifest")
        assert "## Long-Term Memories" in manifest_text
        assert "## Short-Term Memories" in manifest_text
        assert "| File |" in manifest_text  # table headers present

        # Check context file
        ctx_text = (base / "long_term" / "personal_context.md").read_text()
        assert "## Lives in Denver" in ctx_text
