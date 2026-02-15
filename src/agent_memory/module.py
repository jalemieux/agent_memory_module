from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Callable

from agent_memory.models import Memory, MemoryAction, IngestResult
from agent_memory.prompts import PromptBuilder
from agent_memory.storage import StorageManager
from agent_memory.lifecycle import LifecycleManager


class MemoryModule:
    def __init__(
        self,
        storage_path: str,
        llm_client: Callable[[str], str],
        confirmation_callback: Callable[[MemoryAction], bool],
    ):
        self._storage = StorageManager(storage_path)
        self._prompts = PromptBuilder()
        self._lifecycle = LifecycleManager(self._storage)
        self._llm = llm_client
        self._confirmation = confirmation_callback
        self._storage.initialize()

    def search(self, query: str, context: str = "") -> list[Memory]:
        manifest = self._storage.read_manifest()
        all_memories = self._storage.read_all_long_term()

        if not all_memories:
            return []

        # Build memory text for the prompt
        memories_text = "\n".join(
            f"- [{m.id}] ({m.category}, {m.significance}): {m.content}"
            for m in all_memories
        )

        prompt = self._prompts.build_search_prompt(
            query=query,
            context=context,
            manifest=manifest,
            memories_text=memories_text,
        )

        response = self._llm(prompt)
        ranked_ids = json.loads(response)

        # Return memories in the order the LLM ranked them
        memory_map = {m.id: m for m in all_memories}
        return [memory_map[mid] for mid in ranked_ids if mid in memory_map]

    def ingest(self, conversation: list[dict]) -> IngestResult:
        # Load existing long-term memories for contradiction detection
        existing = self._storage.read_all_long_term()
        existing_text = "\n".join(
            f"- [{m.id}] ({m.category}): {m.content}" for m in existing
        ) if existing else ""

        # Ask LLM to extract memories
        prompt = self._prompts.build_extract_prompt(
            conversation=conversation,
            existing_memories_text=existing_text,
        )
        response = self._llm(prompt)
        candidates = json.loads(response)

        session_date = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        existing_map = {m.id: m for m in existing}

        short_term_count = 0
        promoted_count = 0
        updated_count = 0

        for candidate in candidates:
            memory = Memory(
                id=uuid.uuid4().hex[:8],
                content=candidate["content"],
                category=candidate["category"],
                significance=candidate["significance"],
                created=datetime.now(timezone.utc),
                source=candidate.get("source", "Inferred from conversation"),
            )

            # Always write to short-term
            self._lifecycle.write_short_term(memory, session_date)
            short_term_count += 1

            contradicts_id = candidate.get("contradicts_memory_id")

            if contradicts_id and contradicts_id in existing_map:
                # Contradiction — propose update
                old_memory = existing_map[contradicts_id]
                action = MemoryAction(
                    type="update",
                    memory=memory,
                    reason=f"New information contradicts existing memory: {old_memory.content}",
                    old_memory=old_memory,
                )
                if self._confirmation(action):
                    superseding = Memory(
                        id=memory.id,
                        content=memory.content,
                        category=memory.category,
                        significance=memory.significance,
                        created=memory.created,
                        source=memory.source,
                        supersedes=old_memory.id,
                    )
                    self._lifecycle.update(old_memory, superseding)
                    updated_count += 1

            elif memory.significance == "high":
                # High significance — propose promotion
                action = MemoryAction(
                    type="promote",
                    memory=memory,
                    reason="High-significance memory extracted from conversation",
                )
                if self._confirmation(action):
                    self._lifecycle.promote(memory)
                    promoted_count += 1

        return IngestResult(
            short_term_count=short_term_count,
            promoted_count=promoted_count,
            updated_count=updated_count,
        )
