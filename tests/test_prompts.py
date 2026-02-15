from agent_memory.prompts import PromptBuilder


class TestSearchPrompt:
    def test_build_search_prompt_includes_query(self):
        pb = PromptBuilder()
        prompt = pb.build_search_prompt(
            query="What email preferences does the user have?",
            context="User is asking about report delivery",
            manifest="# Memory Manifest\n...",
            memories_text="## Prefers email for reports\n...",
        )
        assert "email preferences" in prompt
        assert "report delivery" in prompt

    def test_build_search_prompt_includes_manifest(self):
        pb = PromptBuilder()
        manifest = "| long_term/preferences.md | preferences | How the user likes things done | 3 | 2026-02-14 |"
        prompt = pb.build_search_prompt(
            query="test",
            context="",
            manifest=manifest,
            memories_text="some memories",
        )
        assert "preferences.md" in prompt

    def test_build_search_prompt_requests_json_output(self):
        pb = PromptBuilder()
        prompt = pb.build_search_prompt(
            query="test",
            context="",
            manifest="",
            memories_text="",
        )
        assert "JSON" in prompt


class TestExtractPrompt:
    def test_build_extract_prompt_includes_conversation(self):
        pb = PromptBuilder()
        conversation = [
            {"role": "user", "content": "I just moved to Denver"},
            {"role": "assistant", "content": "That's exciting!"},
        ]
        prompt = pb.build_extract_prompt(
            conversation=conversation,
            existing_memories_text="",
        )
        assert "Denver" in prompt

    def test_build_extract_prompt_references_categories(self):
        pb = PromptBuilder()
        prompt = pb.build_extract_prompt(
            conversation=[{"role": "user", "content": "hello"}],
            existing_memories_text="",
        )
        assert "preferences" in prompt
        assert "personal_context" in prompt

    def test_build_extract_prompt_requests_json_output(self):
        pb = PromptBuilder()
        prompt = pb.build_extract_prompt(
            conversation=[{"role": "user", "content": "hello"}],
            existing_memories_text="",
        )
        assert "JSON" in prompt

    def test_build_extract_prompt_includes_existing_memories(self):
        pb = PromptBuilder()
        existing = "## Lives in Portland\n- **id:** old1\n..."
        prompt = pb.build_extract_prompt(
            conversation=[{"role": "user", "content": "I moved to Denver"}],
            existing_memories_text=existing,
        )
        assert "Portland" in prompt
