# Agent Memory Module

A self-contained Python library that gives LLMs persistent, user-controlled memory. Stores memories as human-readable Markdown files with a two-tier hierarchy (short-term and long-term) and user confirmation gates for all durable changes.

## Features

- **LLM-provider agnostic** — caller provides an LLM callable, module handles all prompt construction
- **File-based Markdown storage** — human-readable, inspectable, editable
- **Two-tier memory hierarchy** — short-term (ephemeral) and long-term (confirmed by user)
- **User confirmation gates** — promotions and updates require explicit user approval via callback
- **Contradiction detection** — flags when new information conflicts with existing long-term memories
- **Archival, not deletion** — superseded memories are archived with an audit trail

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

# Later, search for relevant memories
results = memory.search("where does the user live?")
for m in results:
    print(f"[{m.significance}] {m.content}")
```

## Memory Categories (v1)

| Category | Description |
|----------|-------------|
| `preferences` | How the user likes things done |
| `personal_context` | Who they are, where, what they do |

## Storage Structure

```
storage_path/
├── manifest.md              # Index of all memory files
├── short_term/
│   └── session_YYYY-MM-DD.md
├── long_term/
│   ├── preferences.md
│   └── personal_context.md
└── archive/
    └── (superseded entries)
```

## Testing

```bash
pytest -v
```
