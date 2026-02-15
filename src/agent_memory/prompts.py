from __future__ import annotations


class PromptBuilder:
    def build_search_prompt(
        self,
        query: str,
        context: str,
        manifest: str,
        memories_text: str,
    ) -> str:
        return f"""You are a memory retrieval system. A user's LLM assistant needs to find relevant memories.

## Query
{query}

## Conversation Context
{context}

## Memory Manifest
{manifest}

## Memory Entries
{memories_text}

## Instructions
Search through the memory entries above and return the ones most relevant to the query.
Rank them by relevance, with the most relevant first.
Return ONLY a JSON array of memory IDs, ordered by relevance. Example:
["id1", "id2", "id3"]

If no memories are relevant, return an empty array: []

Respond with ONLY the JSON array, no other text."""

    def build_extract_prompt(
        self,
        conversation: list[dict],
        existing_memories_text: str,
    ) -> str:
        conv_text = "\n".join(
            f"**{msg['role']}:** {msg['content']}" for msg in conversation
        )

        return f"""You are a memory extraction system. Analyze the following conversation and extract facts worth remembering.

## Categories
Extract ONLY facts that fit these categories:
- **preferences**: How the user likes things done (communication style, tool choices, workflow preferences)
- **personal_context**: Who the user is (location, role, job, life events, relationships)

## Conversation
{conv_text}

## Existing Long-Term Memories
{existing_memories_text if existing_memories_text else "(none)"}

## Instructions
Extract memorable facts from the conversation. For each fact:
1. Assign a category: "preferences" or "personal_context"
2. Assign significance: "high" (life events, explicit instructions, persistent preferences), "medium" (recurring interests, tool preferences), or "low" (transient details)
3. Check if it contradicts any existing memory listed above

Return a JSON array of objects. Each object has:
- "content": the fact to remember (concise, one sentence)
- "category": "preferences" or "personal_context"
- "significance": "high", "medium", or "low"
- "source": how this was derived ("User explicitly stated" or "Inferred from conversation")
- "contradicts_memory_id": ID of the existing memory this contradicts, or null

Example:
[{{"content": "User prefers email for report delivery", "category": "preferences", "significance": "high", "source": "User explicitly stated", "contradicts_memory_id": null}}]

If nothing worth remembering, return an empty array: []

Respond with ONLY the JSON array, no other text."""
