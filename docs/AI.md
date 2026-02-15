# Architecture Map

## Component Graph

```
MemoryModule →creates→ StorageManager
MemoryModule →creates→ PromptBuilder
MemoryModule →creates→ LifecycleManager (injects StorageManager)
MemoryModule →calls→ llm_client (injected Callable[[str], str])
MemoryModule →calls→ confirmation_callback (injected Callable[[MemoryAction], bool])
LifecycleManager →calls→ StorageManager
```

All intelligence is in the LLM. Module is a thin orchestrator: storage + prompts + lifecycle + confirmation gates.

## File Map

```
src/agent_memory/__init__.py:1-2      — re-exports: Memory, MemoryAction, Message, IngestResult, MemoryModule
src/agent_memory/models.py:1-54       — Memory, MemoryAction, IngestResult, Message (type alias)
src/agent_memory/storage.py:1-177     — StorageManager (file I/O, manifest, archival, markdown parsing)
src/agent_memory/prompts.py:1-76      — PromptBuilder (search + extract prompt construction)
src/agent_memory/lifecycle.py:1-31    — LifecycleManager (promote, update, write_short_term)
src/agent_memory/module.py:1-130      — MemoryModule (public API: search, ingest)
```

## Data Models

### Memory (models.py:11-29, frozen dataclass)

```
id: str                    — uuid4().hex[:8], 8-char hex
content: str               — one-sentence fact
category: str              — MUST be in {"preferences", "personal_context"}
significance: str          — MUST be in {"high", "medium", "low"}
created: datetime           — UTC timestamp
source: str                — "User explicitly stated" | "Inferred from conversation"
supersedes: str | None     — id of replaced memory, default None
```

Validation: `__post_init__` raises ValueError if category or significance invalid.

### MemoryAction (models.py:32-43, frozen dataclass)

```
type: str                  — MUST be in {"promote", "update", "delete"}
memory: Memory             — the new/proposed memory
reason: str                — human-readable explanation
old_memory: Memory | None  — existing memory being replaced (for "update"), default None
```

### IngestResult (models.py:46-50, frozen dataclass)

```
short_term_count: int      — total facts extracted (always written to short-term)
promoted_count: int        — facts promoted to long-term (user approved)
updated_count: int         — existing memories updated via contradiction (user approved)
```

### Message (models.py:54)

```
Message = dict  # {"role": str, "content": str}
```

## All Method Signatures

### MemoryModule (module.py:14-130)

```python
def __init__(self, storage_path: str, llm_client: Callable[[str], str], confirmation_callback: Callable[[MemoryAction], bool]) -> None
def search(self, query: str, context: str = "") -> list[Memory]
def ingest(self, conversation: list[dict]) -> IngestResult
```

### StorageManager (storage.py:21-177)

```python
def __init__(self, storage_path: str) -> None
def initialize(self) -> None
def read_manifest(self) -> str
def write_memory(self, relative_path: str, memories: list[Memory]) -> None
def append_memory(self, relative_path: str, memory: Memory) -> None
def read_memories(self, relative_path: str) -> list[Memory]
def read_all_long_term(self) -> list[Memory]
def update_manifest(self) -> None
def archive_memory(self, relative_path: str, memory: Memory) -> None
# private:
def _format_entry(self, memory: Memory) -> str
def _category_from_path(self, relative_path: str) -> str
def _parse_entries(self, text: str, category: str) -> list[Memory]
def _category_description(category: str) -> str  # @staticmethod
```

### PromptBuilder (prompts.py:4-76)

```python
def build_search_prompt(self, query: str, context: str, manifest: str, memories_text: str) -> str
def build_extract_prompt(self, conversation: list[dict], existing_memories_text: str) -> str
```

### LifecycleManager (lifecycle.py:14-31)

```python
def __init__(self, storage: StorageManager) -> None
def promote(self, memory: Memory) -> None
def update(self, old_memory: Memory, new_memory: Memory) -> None
def write_short_term(self, memory: Memory, session_date: str) -> None
```

## Category-to-File Mapping (lifecycle.py:8-11)

```python
CATEGORY_FILES = {
    "preferences": "long_term/preferences.md",
    "personal_context": "long_term/personal_context.md",
}
```

## Data Flow: search(query, context)

```
1. manifest = storage.read_manifest()
2. all_memories = storage.read_all_long_term()
3. if not all_memories: return []
4. memories_text = join each as "- [{id}] ({category}, {significance}): {content}"
5. prompt = prompts.build_search_prompt(query, context, manifest, memories_text)
6. response = llm(prompt)                    # single LLM call
7. ranked_ids = json.loads(response)          # expects: ["id1", "id2"] or []
8. return [memory_map[id] for id in ranked_ids if id in memory_map]
```

## Data Flow: ingest(conversation)

```
1. existing = storage.read_all_long_term()
2. existing_text = join each as "- [{id}] ({category}): {content}"
3. prompt = prompts.build_extract_prompt(conversation, existing_text)
4. response = llm(prompt)                    # single LLM call
5. candidates = json.loads(response)          # expects: [{content, category, significance, source, contradicts_memory_id}] or []
6. for each candidate:
   a. memory = Memory(id=uuid4().hex[:8], ...from candidate fields...)
   b. lifecycle.write_short_term(memory, today)     # ALWAYS
   c. if candidate.contradicts_memory_id AND id exists in existing:
      - action = MemoryAction(type="update", memory=memory, old_memory=existing[id])
      - if confirmation_callback(action):
        - superseding = Memory(...same fields..., supersedes=old_memory.id)
        - lifecycle.update(old_memory, superseding)   # archives old, appends new
   d. elif memory.significance == "high":
      - action = MemoryAction(type="promote", memory=memory)
      - if confirmation_callback(action):
        - lifecycle.promote(memory)                   # appends to long_term/{category}.md
   e. else: stays in short-term only
7. return IngestResult(short_term_count, promoted_count, updated_count)
```

## LLM JSON Contract

### Search Response

LLM receives: query + context + manifest + formatted memory entries.
LLM must return: JSON array of memory ID strings, ranked by relevance.

```json
["a1b2c3d4", "e5f6g7h8"]
```

Empty: `[]`

### Extract Response

LLM receives: formatted conversation + existing long-term memories.
LLM must return: JSON array of extracted fact objects.

```json
[
  {
    "content": "User prefers email for report delivery",
    "category": "preferences",
    "significance": "high",
    "source": "User explicitly stated",
    "contradicts_memory_id": null
  }
]
```

Empty: `[]`
`contradicts_memory_id`: string (existing memory ID) or null.

## Storage Layout

```
{storage_path}/
  manifest.md                          — auto-generated index of all memory files
  short_term/
    session_YYYY-MM-DD.md              — ephemeral facts from that day's session
  long_term/
    preferences.md                     — user-confirmed preferences
    personal_context.md                — user-confirmed personal facts
  archive/
    preferences.md                     — superseded preference entries
    personal_context.md                — superseded personal context entries
```

## Markdown Entry Format

Each memory entry in a .md file (storage.py:69-80):

```markdown
## User prefers email for reports
- **id:** a1b2c3d4
- **created:** 2026-02-14T10:30:00+00:00
- **significance:** high
- **source:** User explicitly stated
- **content:** User prefers email for reports
- **supersedes:** (none)

---

```

Parsing regex (storage.py:97): `\*\*{key}:\*\*\s*(.+)` for each of: id, created, significance, source, content, supersedes.
Block split (storage.py:90): `\n---\n`
`supersedes` value `(none)` maps to `None`.

## Test Map

```
models.py      → tests/test_models.py       (7 tests)
storage.py     → tests/test_storage.py       (12 tests)
prompts.py     → tests/test_prompts.py       (7 tests)
lifecycle.py   → tests/test_lifecycle.py      (4 tests)
module.py      → tests/test_module.py         (10 tests)
(integration)  → tests/test_integration.py    (3 tests)  — full round-trip workflows
(e2e)          → tests/test_e2e.py            (6 tests)  — multi-session realistic scenarios
```

Total: 49 tests.

## Test Fixtures (tests/conftest.py)

```python
storage_path(tmp_path)          — str, temporary directory for memory storage
mock_llm_client()               — Callable with .responses list (queue, pops from front, defaults to "[]")
mock_confirmation_callback()    — Callable that always returns True, has .calls list tracking MemoryAction args
```
