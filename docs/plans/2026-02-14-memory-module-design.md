# Memory Module Design

## Overview

A self-contained Python library that gives LLMs persistent, user-controlled memory via file-based storage and LLM-assisted analysis. The module is LLM-provider agnostic — the caller provides an LLM callable and a confirmation callback.

## Approach

Thin Orchestrator — the module owns no intelligence. All reasoning (extraction, ranking, significance scoring, conflict detection) is delegated to the caller-provided LLM via crafted prompts. The module's value is in storage structure, lifecycle management, and prompt engineering.

## Interface

```python
class MemoryModule:
    def __init__(
        storage_path: str,
        llm_client: Callable[[str], str],
        confirmation_callback: Callable[[MemoryAction], bool],
    )

    def search(query: str, context: str = "") -> list[Memory]
    def ingest(conversation: list[Message]) -> IngestResult
```

- `llm_client`: takes a string prompt, returns a string response. Module handles all prompt construction.
- `confirmation_callback`: receives a structured `MemoryAction`, returns bool. Caller decides how to present to user.

## Architecture

```
Calling Agent
  |-- search(query) ----------> MemoryModule
  |-- ingest(conversation) ---> MemoryModule
  +-- confirmation_callback <-- MemoryModule
                                     |
                              +------+------+
                              |  Internal    |
                              |              |
                              | StorageManager    -- file I/O
                              | PromptBuilder     -- prompt crafting
                              | LifecycleManager  -- promote/demote/archive
                              +------+------+
                                     |
                              File System
                              storage_path/
                              +-- manifest.md
                              +-- short_term/
                              |   +-- session_YYYY-MM-DD.md
                              +-- long_term/
                              |   +-- preferences.md
                              |   +-- personal_context.md
                              +-- archive/
```

## Categories (v1)

| Category | File | What goes here |
|----------|------|----------------|
| preferences | long_term/preferences.md | How the user likes things done |
| personal_context | long_term/personal_context.md | Who they are, where, what they do |

## Data Model

```python
@dataclass
class Memory:
    id: str
    content: str
    category: str
    significance: str       # high | medium | low
    created: datetime
    source: str             # how this memory was derived
    supersedes: str | None  # id of memory this replaces

@dataclass
class MemoryAction:
    type: str               # promote | update | delete
    memory: Memory
    reason: str             # why the module is proposing this
    old_memory: Memory | None  # the entry being replaced, if any

Message = dict  # keys: role, content
```

## Manifest Format

```markdown
# Memory Manifest

## Long-Term Memories
| File | Category | Description | Entries | Updated |
|------|----------|-------------|---------|---------|
| long_term/preferences.md | preferences | Communication and workflow preferences | 3 | 2026-02-14 |
| long_term/personal_context.md | personal_context | Life context, location, role | 2 | 2026-02-14 |

## Short-Term Memories
| File | Session | Entries | Expires |
|------|---------|---------|---------|
| short_term/session_2026-02-14.md | 2026-02-14 | 5 | 2026-02-21 |
```

## Memory Entry Format

```markdown
## Prefers email for research delivery
- **id:** a1b2c3
- **created:** 2026-02-14T10:30:00Z
- **significance:** high
- **source:** User explicitly stated preference
- **content:** User wants all research reports delivered via email, not chat.
- **supersedes:** (none)

---
```

## Operations

### Search (single LLM call)

1. `StorageManager.read_manifest()`
2. `StorageManager.read_files()` — load relevant files
3. `PromptBuilder.build_search_prompt(query, context, manifest, entries)` — "Given these memories and the query, return ranked matches"
4. `llm_client(prompt)` — returns ranked entries
5. Return `list[Memory]`

### Ingest (one LLM call + confirmation callbacks)

1. `PromptBuilder.build_extract_prompt(conversation)` — "Extract facts matching **preferences** and **personal_context**. Score significance. Flag contradictions with existing long-term memories."
2. `llm_client(prompt)` — returns extracted candidates
3. For each candidate:
   - low/medium significance: write to `short_term/`
   - high significance: write to `short_term/` AND flag for promotion
4. For each promotion candidate:
   - `confirmation_callback(MemoryAction)` — returns bool
   - confirmed: `LifecycleManager.promote(memory)`
   - declined: stays in short-term, expires normally
5. For each contradiction detected:
   - `confirmation_callback(MemoryAction type=update)` — returns bool
   - confirmed: `LifecycleManager.update(old, new)`
   - declined: new entry stays short-term
6. `StorageManager.update_manifest()`

## Lifecycle Rules

- Short-term entries expire after 7 days of inactivity (configurable)
- Promotion to long-term requires user confirmation via callback
- Demotion/update requires user confirmation, framed as "update" not "delete"
- Superseded entries move to `archive/` with a `supersedes` link
- Stale long-term entries (90+ days unreferenced) flagged for archival at next ingest

## Constraints

- All files human-readable Markdown
- Module is LLM-provider agnostic (caller provides LLM callable)
- No external dependencies beyond standard library
