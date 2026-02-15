# Constraints & Gotchas

## Invariants

```
ASSERT: All Memory and MemoryAction instances are frozen (immutable). Never mutate — create new instances.
ASSERT: Memory.category ∈ {"preferences", "personal_context"} — enforced in __post_init__
ASSERT: Memory.significance ∈ {"high", "medium", "low"} — enforced in __post_init__
ASSERT: MemoryAction.type ∈ {"promote", "update", "delete"} — enforced in __post_init__
ASSERT: Every search() call makes exactly 1 LLM call (or 0 if no memories exist)
ASSERT: Every ingest() call makes exactly 1 LLM call
ASSERT: All durable writes (promote, update) require confirmation_callback to return True
ASSERT: Every extracted fact is written to short-term BEFORE any promotion/update attempt
ASSERT: lifecycle.py never does raw file I/O — always delegates to StorageManager
ASSERT: module.py never does raw file I/O — always delegates to lifecycle or storage
ASSERT: Zero external dependencies — standard library only
```

## Breaking Change Risks

```
IF YOU CHANGE storage.py _format_entry() output format:
  THEN _parse_entries() regex will break
  THEN all existing .md memory files become unparseable
  FIX: update _parse_entries() regex AND migrate existing files

IF YOU CHANGE the JSON contract in prompts.py:
  THEN module.py json.loads() + field access breaks (search: line 49, ingest: lines 68-91)
  FIX: update module.py parsing to match new schema

IF YOU CHANGE Memory dataclass fields:
  THEN storage.py _format_entry() and _parse_entries() break
  THEN existing .md files missing the field cause KeyError or bad defaults
  FIX: update both storage methods, add default handling for missing fields in _parse_entries

IF YOU CHANGE VALID_CATEGORIES:
  THEN CATEGORY_FILES in lifecycle.py must match (KeyError on promote/update otherwise)
  THEN _category_description in storage.py should be updated
  THEN prompts.py category descriptions should be updated

IF YOU CHANGE CATEGORY_FILES paths in lifecycle.py:
  THEN storage.py _category_from_path() may return wrong category (it derives from filename stem)
  FIX: keep filename stems matching category names

IF YOU CHANGE the block separator from "\n---\n":
  THEN _parse_entries() re.split breaks
  THEN all existing files become single unparseable blocks

IF YOU CHANGE Memory.id generation (uuid4().hex[:8]):
  THEN existing supersedes links become orphaned
  NO existing code validates supersedes IDs resolve to real memories
```

## Validation Boundaries

```
VALIDATED (will raise/reject):
  - Memory.category not in VALID_CATEGORIES → ValueError at construction
  - Memory.significance not in VALID_SIGNIFICANCE → ValueError at construction
  - MemoryAction.type not in VALID_ACTION_TYPES → ValueError at construction

NOT VALIDATED (caller/LLM must get right):
  - LLM response is valid JSON → json.loads will raise JSONDecodeError if not
  - LLM response matches expected schema → KeyError if missing fields
  - Memory.id uniqueness → not checked, duplicate IDs cause undefined behavior in search ranking
  - Memory.supersedes points to existing ID → not checked, orphaned links silently accepted
  - Conversation list[dict] has "role" and "content" keys → KeyError in prompts.py:42 if missing
  - contradicts_memory_id from LLM is valid → silently ignored if not found in existing_map
```

## Storage Atomicity

```
WARNING: No transactions. Operations are not atomic.
  - write_memory() overwrites entire file (last writer wins)
  - append_memory() reads then writes (race condition if concurrent)
  - archive_memory() does read → filter → write source → append archive (3 operations, can fail mid-way)
  - update_manifest() regenerates from current file state (stale if called between mutations)

CONVENTION: lifecycle methods call update_manifest() after mutations
EXCEPTION: write_short_term() does NOT call update_manifest() (short-term is ephemeral)
```

## Edge Cases

```
Empty memory store:
  - search() returns [] without calling LLM (module.py:32-33)
  - ingest() works fine, existing_text becomes "" (module.py:58-60)

Multiple sessions same day:
  - write_short_term appends to same session_YYYY-MM-DD.md file (not overwrite)

Archive files don't exist yet:
  - append_memory() creates parent dirs and file on first write (storage.py:48)

Category derived from filename:
  - _category_from_path("long_term/preferences.md") → "preferences" (stem match)
  - _category_from_path("short_term/session_2026-01-01.md") → "preferences" (fallback default!)
  - short-term files get wrong category from _category_from_path but this only matters
    if you read short-term via read_memories() — read_all_long_term() only reads long_term/

Empty .md files:
  - _parse_entries("", category) returns [] (empty blocks filtered at storage.py:93-94)

Manifest drift:
  - manifest.md reflects state at last update_manifest() call
  - search() reads manifest but only uses it for context in the LLM prompt
  - actual memory retrieval uses read_all_long_term() which reads files directly
  - stale manifest affects LLM ranking quality but not correctness

LLM returns IDs not in memory_map:
  - silently skipped in search() (module.py:53 "if mid in memory_map")
  - this means LLM hallucinating IDs is safe — they're filtered out

Confirmation callback declining:
  - memory stays in short-term only
  - no long-term side effects
  - counts reflect only approved actions
```

## Dependencies Between Files (import graph)

```
module.py → models.py, prompts.py, storage.py, lifecycle.py
lifecycle.py → models.py, storage.py
storage.py → models.py
prompts.py → (none, standalone)
models.py → (none, standalone)
__init__.py → models.py, module.py

No circular dependencies. Safe import order: models → storage → prompts → lifecycle → module
```
