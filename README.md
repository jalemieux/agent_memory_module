# Agent Memory Module

A self-contained Python library that gives LLMs persistent, user-controlled memory. Stores memories as human-readable Markdown files with a two-tier hierarchy (short-term and long-term) and user confirmation gates for all durable changes.

## Features

- **LLM-provider agnostic** — caller provides an LLM callable (`str -> str`), module handles all prompt construction
- **File-based Markdown storage** — human-readable, inspectable, manually editable
- **Two-tier memory hierarchy** — short-term (ephemeral, per-session) and long-term (confirmed by user)
- **User confirmation gates** — promotions and updates require explicit user approval via callback
- **Contradiction detection** — flags when new information conflicts with existing long-term memories
- **Archival, not deletion** — superseded memories move to `archive/` with a `supersedes` audit trail
- **Zero external dependencies** — standard library only (Python 3.11+)

## Installation

```bash
pip install -e ".[dev]"
```

## Quick Start

```python
from agent_memory import MemoryModule

def my_llm(prompt: str) -> str:
    # Your LLM call here (OpenAI, Anthropic, local model, etc.)
    return call_your_llm(prompt)

def on_confirmation(action) -> bool:
    # Present to user and return their decision
    print(f"{action.type}: {action.memory.content}")
    print(f"Reason: {action.reason}")
    return input("Confirm? (y/n) ") == "y"

memory = MemoryModule(
    storage_path="./my_memory_store",
    llm_client=my_llm,
    confirmation_callback=on_confirmation,
)

# After a conversation, ingest it
result = memory.ingest([
    {"role": "user", "content": "I just moved to Denver"},
    {"role": "assistant", "content": "Welcome to Denver!"},
])
print(f"Extracted {result.short_term_count} memories, promoted {result.promoted_count}")

# Later, search for relevant memories
results = memory.search("where does the user live?")
for m in results:
    print(f"[{m.significance}] {m.content}")
```

## Architecture

The module follows a **thin orchestrator** pattern — `MemoryModule` owns no intelligence. All reasoning (extraction, ranking, significance scoring, conflict detection) is delegated to the caller-provided LLM via crafted prompts. The module's value is in storage structure, lifecycle management, and prompt engineering.

```
Calling Agent
  |
  |-- search(query) ----------> MemoryModule
  |-- ingest(conversation) ---> MemoryModule
  +-- confirmation_callback <-- MemoryModule
                                     |
                              +------+------+
                              |             |
                              | StorageManager    -- Markdown file I/O
                              | PromptBuilder     -- LLM prompt construction
                              | LifecycleManager  -- promote / update / archive
                              +------+------+
                                     |
                              File System (storage_path/)
```

### Components

| Component | File | Responsibility |
|-----------|------|----------------|
| `MemoryModule` | `module.py` | Public API. Orchestrates search and ingest flows. |
| `StorageManager` | `storage.py` | All file I/O: read/write/append memory entries, manifest updates, archival. |
| `PromptBuilder` | `prompts.py` | Constructs LLM prompts for search (retrieval) and extract (ingestion). |
| `LifecycleManager` | `lifecycle.py` | Memory state transitions: promote to long-term, update with archival, write short-term. |

### Data Models

| Model | File | Purpose |
|-------|------|---------|
| `Memory` | `models.py` | Immutable (frozen dataclass) memory entry with id, content, category, significance, timestamps, and supersedes chain. |
| `MemoryAction` | `models.py` | Describes a proposed action (`promote`, `update`, `delete`) passed to the confirmation callback. |
| `IngestResult` | `models.py` | Summary returned from `ingest()`: counts of short-term writes, promotions, and updates. |
| `Message` | `models.py` | Type alias for conversation messages (`dict` with `role` and `content` keys). |

## API Reference

### `MemoryModule(storage_path, llm_client, confirmation_callback)`

Creates a new memory module instance. Initializes the storage directory structure on first call.

**Parameters:**

| Parameter | Type | Description |
|-----------|------|-------------|
| `storage_path` | `str` | Path to the directory where memory files will be stored. Created automatically if it doesn't exist. |
| `llm_client` | `Callable[[str], str]` | Function that takes a prompt string and returns an LLM response string. The module constructs all prompts internally. |
| `confirmation_callback` | `Callable[[MemoryAction], bool]` | Function called when the module wants to promote a memory to long-term or update an existing one. Receives a `MemoryAction` describing the proposed change. Return `True` to approve, `False` to decline. |

### `MemoryModule.search(query, context="")`

Searches long-term memories for entries relevant to the query.

```python
results = memory.search(
    query="What are the user's communication preferences?",
    context="User is asking about report delivery",
)
# Returns: list[Memory] ordered by relevance (most relevant first)
```

**How it works:**
1. Reads the manifest and all long-term memory entries
2. Sends them to the LLM with the query, asking for relevance ranking
3. Returns `Memory` objects in the LLM's ranked order

**LLM call:** 1 call. The LLM receives all long-term memories and returns a JSON array of matching memory IDs ranked by relevance.

### `MemoryModule.ingest(conversation)`

Analyzes a conversation and extracts memorable facts.

```python
result = memory.ingest([
    {"role": "user", "content": "I prefer dark mode in all my tools"},
    {"role": "assistant", "content": "Noted! I'll keep that in mind."},
])
# Returns: IngestResult(short_term_count=1, promoted_count=1, updated_count=0)
```

**How it works:**
1. Reads existing long-term memories for contradiction detection
2. Sends the conversation + existing memories to the LLM for fact extraction
3. For each extracted fact:
   - **Always** written to short-term (`short_term/session_YYYY-MM-DD.md`)
   - If **high significance** and no contradiction: proposes promotion via `confirmation_callback`
   - If **contradicts** an existing memory: proposes update via `confirmation_callback`
   - If **low/medium significance**: stays in short-term only
4. Approved promotions are written to long-term; approved updates archive the old entry and write the new one

**LLM call:** 1 call. The LLM receives the conversation and existing memories, and returns a JSON array of extracted facts with category, significance, source, and contradiction info.

### `IngestResult`

```python
@dataclass(frozen=True)
class IngestResult:
    short_term_count: int   # Total facts extracted (all go to short-term)
    promoted_count: int     # Facts promoted to long-term (user approved)
    updated_count: int      # Existing memories updated (user approved contradiction)
```

### `Memory`

```python
@dataclass(frozen=True)
class Memory:
    id: str                    # Unique 8-char hex identifier
    content: str               # The fact being remembered (one sentence)
    category: str              # "preferences" or "personal_context"
    significance: str          # "high", "medium", or "low"
    created: datetime          # UTC timestamp
    source: str                # How derived: "User explicitly stated" or "Inferred from conversation"
    supersedes: str | None     # ID of the memory this replaces (if any)
```

**Validation:** `category` must be in `{"preferences", "personal_context"}`. `significance` must be in `{"high", "medium", "low"}`. Invalid values raise `ValueError` at construction.

### `MemoryAction`

Passed to your `confirmation_callback` when the module proposes a change.

```python
@dataclass(frozen=True)
class MemoryAction:
    type: str                  # "promote", "update", or "delete"
    memory: Memory             # The new memory being proposed
    reason: str                # Human-readable explanation
    old_memory: Memory | None  # The existing memory being replaced (for "update" actions)
```

**Example callback implementation:**

```python
def on_confirmation(action):
    if action.type == "promote":
        print(f"New memory: {action.memory.content}")
        print(f"Category: {action.memory.category} | Significance: {action.memory.significance}")
    elif action.type == "update":
        print(f"Replace: {action.old_memory.content}")
        print(f"   With: {action.memory.content}")
    print(f"Reason: {action.reason}")
    return input("Approve? (y/n) ").lower() == "y"
```

## Memory Categories

| Category | Long-term file | What gets stored |
|----------|----------------|------------------|
| `preferences` | `long_term/preferences.md` | How the user likes things done: communication style, tool choices, workflow preferences |
| `personal_context` | `long_term/personal_context.md` | Who the user is: location, role, job, life events, relationships |

## Memory Lifecycle

```
Conversation
    |
    v
[LLM extracts facts]
    |
    v
short_term/session_YYYY-MM-DD.md  <-- ALL extracted facts land here
    |
    |-- low/medium significance: stays here, expires naturally
    |
    |-- high significance:
    |       |
    |       v
    |   confirmation_callback(type="promote")
    |       |
    |       |-- approved --> long_term/{category}.md
    |       +-- declined --> stays in short-term
    |
    +-- contradicts existing memory:
            |
            v
        confirmation_callback(type="update")
            |
            |-- approved --> old entry moves to archive/{category}.md
            |                new entry written to long_term/{category}.md
            |                new entry.supersedes = old entry.id
            +-- declined --> stays in short-term
```

### Significance Levels

| Level | Meaning | Examples | Behavior |
|-------|---------|----------|----------|
| `high` | Life events, explicit instructions, persistent preferences | "I moved to Denver", "Always email me reports" | Proposed for promotion to long-term |
| `medium` | Recurring interests, tool preferences | "Uses VS Code", "Interested in Rust" | Short-term only |
| `low` | Transient details | "Has a meeting Friday", "Working on a deadline" | Short-term only |

## Storage Structure

```
storage_path/
├── manifest.md                    # Index of all memory files with entry counts
├── short_term/
│   └── session_2026-02-14.md      # Today's extracted facts (all significance levels)
├── long_term/
│   ├── preferences.md             # User-confirmed preference memories
│   └── personal_context.md        # User-confirmed personal context memories
└── archive/
    ├── preferences.md             # Superseded preference entries
    └── personal_context.md        # Superseded personal context entries
```

### Manifest Format

The manifest (`manifest.md`) is an auto-generated index that tracks all memory files:

```markdown
# Memory Manifest

## Long-Term Memories
| File | Category | Description | Entries | Updated |
|------|----------|-------------|---------|---------|
| long_term/preferences.md | preferences | How the user likes things done | 3 | 2026-02-14 |
| long_term/personal_context.md | personal_context | Who they are, where, what they do | 2 | 2026-02-14 |

## Short-Term Memories
| File | Session | Entries | Expires |
|------|---------|---------|---------|
| short_term/session_2026-02-14.md | 2026-02-14 | 5 | |
```

### Memory Entry Format

Each memory entry in a Markdown file looks like:

```markdown
## User prefers email for report delivery
- **id:** a1b2c3d4
- **created:** 2026-02-14T10:30:00+00:00
- **significance:** high
- **source:** User explicitly stated
- **content:** User prefers email for report delivery
- **supersedes:** (none)

---
```

Files are human-readable and can be manually edited. The `---` separator divides entries.

## LLM Integration

The module requires a single callable with signature `(str) -> str`. This makes it compatible with any LLM provider:

### OpenAI

```python
from openai import OpenAI

client = OpenAI()

def llm_client(prompt: str) -> str:
    response = client.chat.completions.create(
        model="gpt-4o",
        messages=[{"role": "user", "content": prompt}],
    )
    return response.choices[0].message.content
```

### Anthropic

```python
import anthropic

client = anthropic.Anthropic()

def llm_client(prompt: str) -> str:
    message = client.messages.create(
        model="claude-sonnet-4-5-20250929",
        max_tokens=1024,
        messages=[{"role": "user", "content": prompt}],
    )
    return message.content[0].text
```

### Local Model (Ollama)

```python
import requests

def llm_client(prompt: str) -> str:
    response = requests.post("http://localhost:11434/api/generate", json={
        "model": "llama3",
        "prompt": prompt,
        "stream": False,
    })
    return response.json()["response"]
```

## LLM Contract

The module sends two types of prompts and expects specific JSON responses:

### Search Prompt

**Sends:** Query, conversation context, manifest, and all long-term memory entries.

**Expects:** A JSON array of memory IDs ordered by relevance.

```json
["a1b2c3d4", "e5f6g7h8"]
```

### Extract Prompt

**Sends:** Conversation messages and existing long-term memories.

**Expects:** A JSON array of extracted facts.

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

Each extracted fact must include:
- `content` (str): One-sentence fact to remember
- `category` (str): `"preferences"` or `"personal_context"`
- `significance` (str): `"high"`, `"medium"`, or `"low"`
- `source` (str): `"User explicitly stated"` or `"Inferred from conversation"`
- `contradicts_memory_id` (str | null): ID of the existing memory this contradicts, or `null`

## Testing

```bash
# Run all 43 tests
pytest -v

# Run by component
pytest tests/test_models.py -v       # 7 tests  — data model validation
pytest tests/test_storage.py -v      # 12 tests — file I/O, manifest, archival
pytest tests/test_prompts.py -v      # 7 tests  — prompt construction
pytest tests/test_lifecycle.py -v    # 4 tests  — promote, update, short-term write
pytest tests/test_module.py -v       # 10 tests — MemoryModule search + ingest
pytest tests/test_integration.py -v  # 3 tests  — full round-trip scenarios
```

### Integration Tests

The integration tests verify complete end-to-end flows:

| Test | What it verifies |
|------|------------------|
| `test_ingest_then_search` | Ingest a conversation, promote a memory, then search and find it |
| `test_ingest_contradiction_updates_memory` | Seed a memory, ingest contradicting info, verify old entry archived and new entry in long-term with `supersedes` link |
| `test_declined_promotion_does_not_pollute_long_term` | Decline a promotion, verify nothing reaches long-term storage |

All tests use mock LLM clients (no real API calls) and temporary directories (no filesystem side effects).

## Design Decisions

| Decision | Rationale |
|----------|-----------|
| Markdown storage | Human-readable, inspectable, manually editable. Users can open and modify their memory files directly. |
| Thin orchestrator | Module owns no intelligence — all reasoning delegated to LLM. This keeps the module simple and makes it work with any model quality level. |
| Confirmation gates | Users control what enters long-term memory. No silent persistence. Builds trust. |
| Archive, don't delete | Superseded memories move to `archive/` with a `supersedes` pointer. Nothing is lost. |
| Category from filename | Memory category isn't stored in the entry itself — it's derived from which file the entry lives in (`preferences.md` vs `personal_context.md`). Keeps entries lean. |
| Frozen dataclasses | All models are immutable. Memory entries are never modified in place — updates create new entries and archive old ones. |
| Single LLM call per operation | Both `search` and `ingest` make exactly one LLM call each, keeping latency and cost predictable. |
