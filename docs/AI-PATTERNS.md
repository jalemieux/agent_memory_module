# Patterns & Recipes

## Recipe: Add a New Memory Category

Example: adding `"work_context"` alongside `"preferences"` and `"personal_context"`.

```
1. models.py:6        — add to VALID_CATEGORIES set
2. lifecycle.py:8-11  — add to CATEGORY_FILES: "work_context": "long_term/work_context.md"
3. storage.py:171-176 — add to _category_description()
4. prompts.py:48-50   — add category to extract prompt's ## Categories section
5. tests:
   - test_models.py   — add test: Memory with category="work_context" succeeds
   - test_lifecycle.py — add test: promote() writes to long_term/work_context.md
   - test_prompts.py   — assert extract prompt mentions "work_context"
```

No changes needed to: module.py, storage.py parsing, __init__.py.

## Recipe: Add a New Field to Memory

Example: adding `confidence: float` to Memory.

```
1. models.py:12-19     — add field to Memory dataclass (with default if optional)
2. models.py:21-29     — add validation in __post_init__ if needed
3. storage.py:69-80    — add field to _format_entry() output
4. storage.py:96       — add field name to parse key list
5. storage.py:105-113  — handle field in Memory() construction inside _parse_entries()
6. module.py:78-85     — populate field when constructing Memory in ingest()
7. prompts.py:64-68    — add field to extract prompt's JSON schema description
8. tests:
   - test_models.py    — test construction with new field, test validation
   - test_storage.py   — test round-trip: write → read preserves field
   - test_prompts.py   — assert extract prompt mentions new field
   - test_module.py    — verify ingest creates Memory with correct field value
```

## Recipe: Add a New Public Method to MemoryModule

Pattern observed in search() and ingest():

```
1. Read state:      storage.read_all_long_term() or storage.read_memories(path)
2. Build prompt:    prompts.build_{operation}_prompt(...)
3. Call LLM:        response = self._llm(prompt)              # single call
4. Parse response:  result = json.loads(response)
5. Gate if durable: if self._confirmation(MemoryAction(...)): # only for persistent changes
6. Update storage:  lifecycle.{operation}(...)
7. Return result:   typed dataclass
```

Steps to implement:

```
1. prompts.py       — add build_{operation}_prompt() method
2. models.py        — add result dataclass if new return type needed
3. lifecycle.py     — add lifecycle method if new state transition needed
4. module.py        — add public method following the pattern above
5. __init__.py      — re-export any new model classes
6. tests:
   - test_prompts.py     — verify prompt includes expected content
   - test_module.py      — test with mock LLM + mock confirmation
   - test_integration.py — test full round-trip
```

## Recipe: Modify LLM Prompt Behavior

```
1. prompts.py ONLY    — edit build_search_prompt() or build_extract_prompt()
2. Keep JSON contract stable — same response shape unless you also update:
   - module.py json.loads() parsing (search: line 49, ingest: line 68)
   - module.py field access on parsed candidates (ingest: lines 78-91)
3. test_prompts.py    — update assertions about prompt content
```

## Recipe: Add a New Lifecycle Transition

Example: adding `demote()` to move long-term → short-term.

```
1. models.py:8         — add to VALID_ACTION_TYPES if new action type needed
2. lifecycle.py        — add method: read from long-term, remove, write to short-term
3. module.py           — call from appropriate place with confirmation gate
4. tests:
   - test_lifecycle.py — test the transition method directly
   - test_module.py    — test end-to-end with mock LLM triggering the transition
```

## Recipe: Add a New Storage Operation

```
1. storage.py          — add method to StorageManager
2. lifecycle.py        — call from lifecycle method (lifecycle never does raw I/O)
3. Convention: relative_path is always relative to storage_path base
4. Convention: always call self._storage.update_manifest() after mutations
5. tests:
   - test_storage.py   — test the storage method in isolation
   - test_lifecycle.py — test lifecycle method calls storage correctly
```

## Test Patterns

### Mock LLM Setup

```python
def test_something(storage_path, mock_llm_client, mock_confirmation_callback):
    # Queue LLM responses (consumed in order, FIFO)
    mock_llm_client.responses.append('["id1", "id2"]')           # search response
    mock_llm_client.responses.append('[{"content": "...", ...}]') # extract response

    module = MemoryModule(storage_path, mock_llm_client, mock_confirmation_callback)
    # ... test ...

    # If no responses queued, mock returns "[]"
```

### Selective Confirmation

```python
def test_selective_confirm(storage_path, mock_llm_client):
    def selective_callback(action):
        return action.memory.significance == "high"  # only approve high significance

    module = MemoryModule(storage_path, mock_llm_client, selective_callback)
```

### Assert File System State

```python
from pathlib import Path

path = Path(storage_path)
assert (path / "long_term" / "preferences.md").exists()
content = (path / "long_term" / "preferences.md").read_text()
assert "expected content" in content
```

### Assert Confirmation Calls

```python
assert len(mock_confirmation_callback.calls) == 2
assert mock_confirmation_callback.calls[0].type == "promote"
assert mock_confirmation_callback.calls[1].type == "update"
```

## Naming Conventions

```
Files:      snake_case.py, snake_case.md
Classes:    PascalCase (StorageManager, MemoryModule, LifecycleManager)
Methods:    snake_case (read_all_long_term, build_search_prompt)
Constants:  UPPER_SNAKE (VALID_CATEGORIES, CATEGORY_FILES, EMPTY_MANIFEST)
Test files: test_{module_name}.py
Test funcs: test_{description_of_behavior}
Fixtures:   snake_case, descriptive (mock_llm_client, storage_path)
Memory IDs: uuid4().hex[:8] — 8 hex chars
Paths:      always relative to storage_path (e.g. "long_term/preferences.md")
```
