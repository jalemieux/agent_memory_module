from __future__ import annotations

import json
from typing import Callable

from agent_memory.models import Memory, MemoryAction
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
