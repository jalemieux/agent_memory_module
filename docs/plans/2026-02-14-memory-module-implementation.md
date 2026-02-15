# Memory Module Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Build a self-contained Python library that gives LLMs persistent, user-controlled memory via Markdown file storage and LLM-assisted analysis.

**Architecture:** Thin orchestrator — `MemoryModule` delegates all reasoning to a caller-provided LLM callable. Three internal components handle storage I/O (`StorageManager`), prompt construction (`PromptBuilder`), and memory lifecycle (`LifecycleManager`). Storage is flat Markdown files organized by category.

**Tech Stack:** Python 3.11+, pytest, no external dependencies beyond standard library.

**Design doc:** `docs/plans/2026-02-14-memory-module-design.md`

---

### Task 1: Project Scaffolding

**Files:**
- Create: `pyproject.toml`
- Create: `src/agent_memory/__init__.py`
- Create: `src/agent_memory/models.py` (empty placeholder)
- Create: `tests/__init__.py`
- Create: `tests/conftest.py`

**Step 1: Create pyproject.toml**

```toml
[build-system]
requires = ["setuptools>=68.0"]
build-backend = "setuptools.backends._legacy:_Backend"

[project]
name = "agent-memory"
version = "0.1.0"
description = "Self-contained memory module for LLM personalization"
requires-python = ">=3.11"

[project.optional-dependencies]
dev = ["pytest>=7.0"]

[tool.setuptools.packages.find]
where = ["src"]

[tool.pytest.ini_options]
testpaths = ["tests"]
```

**Step 2: Create package structure**

```
src/agent_memory/__init__.py  — empty
src/agent_memory/models.py    — empty placeholder
tests/__init__.py             — empty
```

**Step 3: Create tests/conftest.py**

```python
import tempfile
import shutil
from pathlib import Path

import pytest


@pytest.fixture
def storage_path(tmp_path):
    """Provides a temporary directory for memory storage."""
    return str(tmp_path / "memory_store")


@pytest.fixture
def mock_llm_client():
    """Returns a mock LLM client that can be configured per test."""
    responses = []

    def client(prompt: str) -> str:
        if responses:
            return responses.pop(0)
        return "[]"

    client.responses = responses
    return client


@pytest.fixture
def mock_confirmation_callback():
    """Returns a mock confirmation callback that approves everything."""
    calls = []

    def callback(action) -> bool:
        calls.append(action)
        return True

    callback.calls = calls
    return callback
```

**Step 4: Install in dev mode and verify pytest runs**

Run: `cd /Users/jac/Dev/src/agent_memory_module && pip install -e ".[dev]"`
Run: `pytest --co -q`
Expected: "no tests ran" (no test files yet), exit 0

**Step 5: Commit**

```bash
git add pyproject.toml src/ tests/
git commit -m "chore: project scaffolding with pytest setup"
```

---

### Task 2: Data Models

**Files:**
- Create: `tests/test_models.py`
- Modify: `src/agent_memory/models.py`
- Modify: `src/agent_memory/__init__.py`

**Step 1: Write the failing test**

`tests/test_models.py`:

```python
from datetime import datetime, timezone

from agent_memory.models import Memory, MemoryAction


class TestMemory:
    def test_create_memory(self):
        m = Memory(
            id="abc123",
            content="User prefers email for reports",
            category="preferences",
            significance="high",
            created=datetime(2026, 2, 14, tzinfo=timezone.utc),
            source="User explicitly stated",
        )
        assert m.id == "abc123"
        assert m.category == "preferences"
        assert m.significance == "high"
        assert m.supersedes is None

    def test_memory_with_supersedes(self):
        m = Memory(
            id="def456",
            content="User moved to Denver",
            category="personal_context",
            significance="high",
            created=datetime(2026, 2, 14, tzinfo=timezone.utc),
            source="User mentioned in conversation",
            supersedes="old789",
        )
        assert m.supersedes == "old789"

    def test_invalid_significance_rejected(self):
        import pytest
        with pytest.raises(ValueError):
            Memory(
                id="x",
                content="x",
                category="preferences",
                significance="critical",
                created=datetime(2026, 2, 14, tzinfo=timezone.utc),
                source="x",
            )

    def test_invalid_category_rejected(self):
        import pytest
        with pytest.raises(ValueError):
            Memory(
                id="x",
                content="x",
                category="hobbies",
                significance="low",
                created=datetime(2026, 2, 14, tzinfo=timezone.utc),
                source="x",
            )


class TestMemoryAction:
    def test_create_promote_action(self):
        m = Memory(
            id="abc123",
            content="Prefers dark mode",
            category="preferences",
            significance="high",
            created=datetime(2026, 2, 14, tzinfo=timezone.utc),
            source="Stated in conversation",
        )
        action = MemoryAction(
            type="promote",
            memory=m,
            reason="User explicitly stated a persistent preference",
        )
        assert action.type == "promote"
        assert action.old_memory is None

    def test_create_update_action_with_old_memory(self):
        old = Memory(
            id="old1",
            content="Lives in Portland",
            category="personal_context",
            significance="high",
            created=datetime(2026, 1, 1, tzinfo=timezone.utc),
            source="Previous conversation",
        )
        new = Memory(
            id="new1",
            content="Lives in Denver",
            category="personal_context",
            significance="high",
            created=datetime(2026, 2, 14, tzinfo=timezone.utc),
            source="User corrected previous info",
            supersedes="old1",
        )
        action = MemoryAction(
            type="update",
            memory=new,
            reason="User relocated from Portland to Denver",
            old_memory=old,
        )
        assert action.type == "update"
        assert action.old_memory.id == "old1"

    def test_invalid_action_type_rejected(self):
        import pytest
        m = Memory(
            id="x",
            content="x",
            category="preferences",
            significance="low",
            created=datetime(2026, 2, 14, tzinfo=timezone.utc),
            source="x",
        )
        with pytest.raises(ValueError):
            MemoryAction(type="archive", memory=m, reason="test")
```

**Step 2: Run test to verify it fails**

Run: `pytest tests/test_models.py -v`
Expected: FAIL — `ImportError: cannot import name 'Memory'`

**Step 3: Write minimal implementation**

`src/agent_memory/models.py`:

```python
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

VALID_CATEGORIES = {"preferences", "personal_context"}
VALID_SIGNIFICANCE = {"high", "medium", "low"}
VALID_ACTION_TYPES = {"promote", "update", "delete"}


@dataclass(frozen=True)
class Memory:
    id: str
    content: str
    category: str
    significance: str
    created: datetime
    source: str
    supersedes: str | None = None

    def __post_init__(self):
        if self.significance not in VALID_SIGNIFICANCE:
            raise ValueError(
                f"significance must be one of {VALID_SIGNIFICANCE}, got '{self.significance}'"
            )
        if self.category not in VALID_CATEGORIES:
            raise ValueError(
                f"category must be one of {VALID_CATEGORIES}, got '{self.category}'"
            )


@dataclass(frozen=True)
class MemoryAction:
    type: str
    memory: Memory
    reason: str
    old_memory: Memory | None = None

    def __post_init__(self):
        if self.type not in VALID_ACTION_TYPES:
            raise ValueError(
                f"type must be one of {VALID_ACTION_TYPES}, got '{self.type}'"
            )


# Type alias for conversation messages
Message = dict  # keys: "role", "content"
```

Update `src/agent_memory/__init__.py`:

```python
from agent_memory.models import Memory, MemoryAction, Message
```

**Step 4: Run test to verify it passes**

Run: `pytest tests/test_models.py -v`
Expected: All 7 tests PASS

**Step 5: Commit**

```bash
git add src/agent_memory/ tests/test_models.py
git commit -m "feat: add Memory, MemoryAction, and Message data models"
```

---

### Task 3: StorageManager — Initialization and Manifest

**Files:**
- Create: `tests/test_storage.py`
- Create: `src/agent_memory/storage.py`

**Step 1: Write the failing tests**

`tests/test_storage.py`:

```python
from pathlib import Path

from agent_memory.storage import StorageManager


class TestStorageInit:
    def test_initialize_creates_directory_structure(self, storage_path):
        sm = StorageManager(storage_path)
        sm.initialize()

        base = Path(storage_path)
        assert base.exists()
        assert (base / "short_term").is_dir()
        assert (base / "long_term").is_dir()
        assert (base / "archive").is_dir()
        assert (base / "manifest.md").is_file()

    def test_initialize_creates_empty_manifest(self, storage_path):
        sm = StorageManager(storage_path)
        sm.initialize()

        manifest = sm.read_manifest()
        assert "# Memory Manifest" in manifest
        assert "## Long-Term Memories" in manifest
        assert "## Short-Term Memories" in manifest

    def test_initialize_is_idempotent(self, storage_path):
        sm = StorageManager(storage_path)
        sm.initialize()
        sm.initialize()  # should not raise or corrupt

        manifest = sm.read_manifest()
        assert "# Memory Manifest" in manifest

    def test_read_manifest_returns_string(self, storage_path):
        sm = StorageManager(storage_path)
        sm.initialize()

        result = sm.read_manifest()
        assert isinstance(result, str)
```

**Step 2: Run test to verify it fails**

Run: `pytest tests/test_storage.py -v`
Expected: FAIL — `ImportError: cannot import name 'StorageManager'`

**Step 3: Write minimal implementation**

`src/agent_memory/storage.py`:

```python
from __future__ import annotations

from pathlib import Path

EMPTY_MANIFEST = """# Memory Manifest

## Long-Term Memories
| File | Category | Description | Entries | Updated |
|------|----------|-------------|---------|---------|

## Short-Term Memories
| File | Session | Entries | Expires |
|------|---------|---------|---------|
"""


class StorageManager:
    def __init__(self, storage_path: str):
        self._base = Path(storage_path)

    def initialize(self) -> None:
        self._base.mkdir(parents=True, exist_ok=True)
        (self._base / "short_term").mkdir(exist_ok=True)
        (self._base / "long_term").mkdir(exist_ok=True)
        (self._base / "archive").mkdir(exist_ok=True)

        manifest_path = self._base / "manifest.md"
        if not manifest_path.exists():
            manifest_path.write_text(EMPTY_MANIFEST)

    def read_manifest(self) -> str:
        return (self._base / "manifest.md").read_text()
```

**Step 4: Run test to verify it passes**

Run: `pytest tests/test_storage.py -v`
Expected: All 4 tests PASS

**Step 5: Commit**

```bash
git add src/agent_memory/storage.py tests/test_storage.py
git commit -m "feat: add StorageManager with init and manifest read"
```

---

### Task 4: StorageManager — Read and Write Memory Files

**Files:**
- Modify: `tests/test_storage.py`
- Modify: `src/agent_memory/storage.py`

**Step 1: Write the failing tests**

Append to `tests/test_storage.py`:

```python
from datetime import datetime, timezone

from agent_memory.models import Memory


class TestStorageReadWrite:
    def test_write_and_read_memory_file(self, storage_path):
        sm = StorageManager(storage_path)
        sm.initialize()

        memory = Memory(
            id="abc123",
            content="User prefers email for reports",
            category="preferences",
            significance="high",
            created=datetime(2026, 2, 14, 10, 30, tzinfo=timezone.utc),
            source="User explicitly stated",
        )
        sm.write_memory("long_term/preferences.md", [memory])

        entries = sm.read_memories("long_term/preferences.md")
        assert len(entries) == 1
        assert entries[0].id == "abc123"
        assert entries[0].content == "User prefers email for reports"
        assert entries[0].category == "preferences"

    def test_write_multiple_entries_to_same_file(self, storage_path):
        sm = StorageManager(storage_path)
        sm.initialize()

        m1 = Memory(
            id="a1",
            content="Prefers dark mode",
            category="preferences",
            significance="medium",
            created=datetime(2026, 2, 14, tzinfo=timezone.utc),
            source="Inferred from conversation",
        )
        m2 = Memory(
            id="a2",
            content="Prefers concise answers",
            category="preferences",
            significance="high",
            created=datetime(2026, 2, 14, tzinfo=timezone.utc),
            source="User explicitly stated",
        )
        sm.write_memory("long_term/preferences.md", [m1, m2])

        entries = sm.read_memories("long_term/preferences.md")
        assert len(entries) == 2

    def test_append_memory_to_existing_file(self, storage_path):
        sm = StorageManager(storage_path)
        sm.initialize()

        m1 = Memory(
            id="a1",
            content="First entry",
            category="preferences",
            significance="low",
            created=datetime(2026, 2, 14, tzinfo=timezone.utc),
            source="test",
        )
        sm.write_memory("long_term/preferences.md", [m1])

        m2 = Memory(
            id="a2",
            content="Second entry",
            category="preferences",
            significance="low",
            created=datetime(2026, 2, 14, tzinfo=timezone.utc),
            source="test",
        )
        sm.append_memory("long_term/preferences.md", m2)

        entries = sm.read_memories("long_term/preferences.md")
        assert len(entries) == 2
        assert entries[1].id == "a2"

    def test_read_nonexistent_file_returns_empty_list(self, storage_path):
        sm = StorageManager(storage_path)
        sm.initialize()

        entries = sm.read_memories("long_term/nonexistent.md")
        assert entries == []

    def test_read_all_long_term_memories(self, storage_path):
        sm = StorageManager(storage_path)
        sm.initialize()

        m1 = Memory(
            id="a1",
            content="Prefers email",
            category="preferences",
            significance="high",
            created=datetime(2026, 2, 14, tzinfo=timezone.utc),
            source="test",
        )
        m2 = Memory(
            id="b1",
            content="Lives in Denver",
            category="personal_context",
            significance="high",
            created=datetime(2026, 2, 14, tzinfo=timezone.utc),
            source="test",
        )
        sm.write_memory("long_term/preferences.md", [m1])
        sm.write_memory("long_term/personal_context.md", [m2])

        all_memories = sm.read_all_long_term()
        assert len(all_memories) == 2
        ids = {m.id for m in all_memories}
        assert ids == {"a1", "b1"}
```

**Step 2: Run test to verify it fails**

Run: `pytest tests/test_storage.py::TestStorageReadWrite -v`
Expected: FAIL — `AttributeError: 'StorageManager' object has no attribute 'write_memory'`

**Step 3: Write minimal implementation**

Add to `src/agent_memory/storage.py`:

```python
import re
from datetime import datetime, timezone

from agent_memory.models import Memory
```

Add these methods to the `StorageManager` class:

```python
    def write_memory(self, relative_path: str, memories: list[Memory]) -> None:
        path = self._base / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        content = ""
        for m in memories:
            content += self._format_entry(m)
        path.write_text(content)

    def append_memory(self, relative_path: str, memory: Memory) -> None:
        path = self._base / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        existing = path.read_text() if path.exists() else ""
        path.write_text(existing + self._format_entry(memory))

    def read_memories(self, relative_path: str) -> list[Memory]:
        path = self._base / relative_path
        if not path.exists():
            return []
        return self._parse_entries(path.read_text())

    def read_all_long_term(self) -> list[Memory]:
        long_term_dir = self._base / "long_term"
        if not long_term_dir.exists():
            return []
        memories = []
        for md_file in sorted(long_term_dir.glob("*.md")):
            memories.extend(self._parse_entries(md_file.read_text()))
        return memories

    def _format_entry(self, memory: Memory) -> str:
        supersedes = memory.supersedes if memory.supersedes else "(none)"
        return (
            f"## {memory.content}\n"
            f"- **id:** {memory.id}\n"
            f"- **created:** {memory.created.isoformat()}\n"
            f"- **significance:** {memory.significance}\n"
            f"- **source:** {memory.source}\n"
            f"- **content:** {memory.content}\n"
            f"- **supersedes:** {supersedes}\n"
            f"\n---\n\n"
        )

    def _parse_entries(self, text: str) -> list[Memory]:
        entries = []
        blocks = re.split(r"\n---\n", text)
        for block in blocks:
            block = block.strip()
            if not block:
                continue
            fields = {}
            for key in ("id", "created", "significance", "source", "content", "supersedes"):
                match = re.search(rf"\*\*{key}:\*\*\s*(.+)", block)
                if match:
                    fields[key] = match.group(1).strip()
            if "id" not in fields or "content" not in fields:
                continue
            supersedes = fields.get("supersedes")
            if supersedes == "(none)":
                supersedes = None
            # Determine category from content context or default
            category = self._infer_category_from_path(block, fields)
            entries.append(Memory(
                id=fields["id"],
                content=fields["content"],
                category=category,
                significance=fields.get("significance", "low"),
                created=datetime.fromisoformat(fields["created"]) if "created" in fields else datetime.now(timezone.utc),
                source=fields.get("source", "unknown"),
                supersedes=supersedes,
            ))
        return entries

    def _infer_category_from_path(self, block: str, fields: dict) -> str:
        # Category is not stored in the entry format — it comes from which file the entry is in.
        # When parsing, caller context determines category. Default to preferences.
        # This will be overridden in read_memories to use the file path.
        return "preferences"
```

**Wait — the category problem.** Entries don't store their category in the Markdown. The category comes from which file they're in. Refactor `read_memories` and `read_all_long_term` to pass the category based on file name:

Replace `read_memories` and `read_all_long_term` and `_parse_entries`:

```python
    def read_memories(self, relative_path: str) -> list[Memory]:
        path = self._base / relative_path
        if not path.exists():
            return []
        category = self._category_from_path(relative_path)
        return self._parse_entries(path.read_text(), category)

    def read_all_long_term(self) -> list[Memory]:
        long_term_dir = self._base / "long_term"
        if not long_term_dir.exists():
            return []
        memories = []
        for md_file in sorted(long_term_dir.glob("*.md")):
            category = md_file.stem  # "preferences" or "personal_context"
            memories.extend(self._parse_entries(md_file.read_text(), category))
        return memories

    def _category_from_path(self, relative_path: str) -> str:
        stem = Path(relative_path).stem
        from agent_memory.models import VALID_CATEGORIES
        if stem in VALID_CATEGORIES:
            return stem
        return "preferences"

    def _parse_entries(self, text: str, category: str) -> list[Memory]:
        entries = []
        blocks = re.split(r"\n---\n", text)
        for block in blocks:
            block = block.strip()
            if not block:
                continue
            fields = {}
            for key in ("id", "created", "significance", "source", "content", "supersedes"):
                match = re.search(rf"\*\*{key}:\*\*\s*(.+)", block)
                if match:
                    fields[key] = match.group(1).strip()
            if "id" not in fields or "content" not in fields:
                continue
            supersedes = fields.get("supersedes")
            if supersedes == "(none)":
                supersedes = None
            entries.append(Memory(
                id=fields["id"],
                content=fields["content"],
                category=category,
                significance=fields.get("significance", "low"),
                created=datetime.fromisoformat(fields["created"]) if "created" in fields else datetime.now(timezone.utc),
                source=fields.get("source", "unknown"),
                supersedes=supersedes,
            ))
        return entries
```

**Step 4: Run test to verify it passes**

Run: `pytest tests/test_storage.py -v`
Expected: All 9 tests PASS

**Step 5: Commit**

```bash
git add src/agent_memory/storage.py tests/test_storage.py
git commit -m "feat: add StorageManager read/write/append for memory files"
```

---

### Task 5: StorageManager — Manifest Updates and Archival

**Files:**
- Modify: `tests/test_storage.py`
- Modify: `src/agent_memory/storage.py`

**Step 1: Write the failing tests**

Append to `tests/test_storage.py`:

```python
class TestManifestUpdate:
    def test_update_manifest_reflects_written_files(self, storage_path):
        sm = StorageManager(storage_path)
        sm.initialize()

        m = Memory(
            id="a1",
            content="Prefers email",
            category="preferences",
            significance="high",
            created=datetime(2026, 2, 14, tzinfo=timezone.utc),
            source="test",
        )
        sm.write_memory("long_term/preferences.md", [m])
        sm.update_manifest()

        manifest = sm.read_manifest()
        assert "preferences.md" in manifest
        assert "preferences" in manifest
        assert "1" in manifest  # entry count

    def test_update_manifest_includes_short_term(self, storage_path):
        sm = StorageManager(storage_path)
        sm.initialize()

        m = Memory(
            id="s1",
            content="Mentioned a deadline Friday",
            category="preferences",
            significance="low",
            created=datetime(2026, 2, 14, tzinfo=timezone.utc),
            source="test",
        )
        sm.write_memory("short_term/session_2026-02-14.md", [m])
        sm.update_manifest()

        manifest = sm.read_manifest()
        assert "session_2026-02-14.md" in manifest


class TestArchival:
    def test_archive_memory_moves_to_archive_dir(self, storage_path):
        sm = StorageManager(storage_path)
        sm.initialize()

        m = Memory(
            id="old1",
            content="Lives in Portland",
            category="personal_context",
            significance="high",
            created=datetime(2026, 1, 1, tzinfo=timezone.utc),
            source="test",
        )
        sm.write_memory("long_term/personal_context.md", [m])
        sm.archive_memory("long_term/personal_context.md", m)

        # Entry removed from long-term file
        remaining = sm.read_memories("long_term/personal_context.md")
        assert len(remaining) == 0

        # Entry exists in archive
        archived = sm.read_memories("archive/personal_context.md")
        assert len(archived) == 1
        assert archived[0].id == "old1"
```

**Step 2: Run test to verify it fails**

Run: `pytest tests/test_storage.py::TestManifestUpdate tests/test_storage.py::TestArchival -v`
Expected: FAIL — `AttributeError: 'StorageManager' object has no attribute 'update_manifest'`

**Step 3: Write minimal implementation**

Add these methods to `StorageManager`:

```python
    def update_manifest(self) -> None:
        lines = ["# Memory Manifest\n"]

        # Long-term section
        lines.append("## Long-Term Memories")
        lines.append("| File | Category | Description | Entries | Updated |")
        lines.append("|------|----------|-------------|---------|---------|")
        long_term_dir = self._base / "long_term"
        if long_term_dir.exists():
            for md_file in sorted(long_term_dir.glob("*.md")):
                category = md_file.stem
                entries = self._parse_entries(md_file.read_text(), category)
                if entries:
                    updated = max(e.created for e in entries).strftime("%Y-%m-%d")
                    description = self._category_description(category)
                    lines.append(
                        f"| long_term/{md_file.name} | {category} | {description} | {len(entries)} | {updated} |"
                    )
        lines.append("")

        # Short-term section
        lines.append("## Short-Term Memories")
        lines.append("| File | Session | Entries | Expires |")
        lines.append("|------|---------|---------|---------|")
        short_term_dir = self._base / "short_term"
        if short_term_dir.exists():
            for md_file in sorted(short_term_dir.glob("*.md")):
                entries = self._parse_entries(md_file.read_text(), "preferences")
                if entries:
                    # Extract session date from filename: session_YYYY-MM-DD.md
                    session = md_file.stem.replace("session_", "")
                    lines.append(
                        f"| short_term/{md_file.name} | {session} | {len(entries)} | |"
                    )
        lines.append("")

        (self._base / "manifest.md").write_text("\n".join(lines))

    def archive_memory(self, relative_path: str, memory: Memory) -> None:
        # Read current entries, remove the one being archived
        category = self._category_from_path(relative_path)
        entries = self._parse_entries(
            (self._base / relative_path).read_text(), category
        )
        remaining = [e for e in entries if e.id != memory.id]
        archived_entry = next((e for e in entries if e.id == memory.id), None)

        # Rewrite source file without the archived entry
        if remaining:
            self.write_memory(relative_path, remaining)
        else:
            (self._base / relative_path).write_text("")

        # Append to archive file
        if archived_entry:
            archive_path = f"archive/{Path(relative_path).name}"
            self.append_memory(archive_path, archived_entry)

    @staticmethod
    def _category_description(category: str) -> str:
        descriptions = {
            "preferences": "How the user likes things done",
            "personal_context": "Who they are, where, what they do",
        }
        return descriptions.get(category, category)
```

**Step 4: Run test to verify it passes**

Run: `pytest tests/test_storage.py -v`
Expected: All 12 tests PASS

**Step 5: Commit**

```bash
git add src/agent_memory/storage.py tests/test_storage.py
git commit -m "feat: add manifest update and memory archival to StorageManager"
```

---

### Task 6: PromptBuilder

**Files:**
- Create: `tests/test_prompts.py`
- Create: `src/agent_memory/prompts.py`

**Step 1: Write the failing tests**

`tests/test_prompts.py`:

```python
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
```

**Step 2: Run test to verify it fails**

Run: `pytest tests/test_prompts.py -v`
Expected: FAIL — `ImportError: cannot import name 'PromptBuilder'`

**Step 3: Write minimal implementation**

`src/agent_memory/prompts.py`:

```python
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
[
  {{"content": "User prefers email for report delivery", "category": "preferences", "significance": "high", "source": "User explicitly stated", "contradicts_memory_id": null}}
]

If nothing worth remembering, return an empty array: []

Respond with ONLY the JSON array, no other text."""
```

**Step 4: Run test to verify it passes**

Run: `pytest tests/test_prompts.py -v`
Expected: All 7 tests PASS

**Step 5: Commit**

```bash
git add src/agent_memory/prompts.py tests/test_prompts.py
git commit -m "feat: add PromptBuilder for search and extract prompts"
```

---

### Task 7: LifecycleManager

**Files:**
- Create: `tests/test_lifecycle.py`
- Create: `src/agent_memory/lifecycle.py`

**Step 1: Write the failing tests**

`tests/test_lifecycle.py`:

```python
from datetime import datetime, timezone

from agent_memory.lifecycle import LifecycleManager
from agent_memory.models import Memory, MemoryAction
from agent_memory.storage import StorageManager


class TestPromotion:
    def test_promote_writes_to_long_term(self, storage_path):
        sm = StorageManager(storage_path)
        sm.initialize()
        lm = LifecycleManager(sm)

        memory = Memory(
            id="a1",
            content="Prefers email for reports",
            category="preferences",
            significance="high",
            created=datetime(2026, 2, 14, tzinfo=timezone.utc),
            source="User explicitly stated",
        )
        lm.promote(memory)

        entries = sm.read_memories("long_term/preferences.md")
        assert len(entries) == 1
        assert entries[0].id == "a1"

    def test_promote_updates_manifest(self, storage_path):
        sm = StorageManager(storage_path)
        sm.initialize()
        lm = LifecycleManager(sm)

        memory = Memory(
            id="a1",
            content="Prefers email",
            category="preferences",
            significance="high",
            created=datetime(2026, 2, 14, tzinfo=timezone.utc),
            source="test",
        )
        lm.promote(memory)

        manifest = sm.read_manifest()
        assert "preferences.md" in manifest


class TestUpdate:
    def test_update_archives_old_and_writes_new(self, storage_path):
        sm = StorageManager(storage_path)
        sm.initialize()

        old = Memory(
            id="old1",
            content="Lives in Portland",
            category="personal_context",
            significance="high",
            created=datetime(2026, 1, 1, tzinfo=timezone.utc),
            source="test",
        )
        sm.write_memory("long_term/personal_context.md", [old])

        lm = LifecycleManager(sm)
        new = Memory(
            id="new1",
            content="Lives in Denver",
            category="personal_context",
            significance="high",
            created=datetime(2026, 2, 14, tzinfo=timezone.utc),
            source="User corrected",
            supersedes="old1",
        )
        lm.update(old_memory=old, new_memory=new)

        # New entry in long-term
        current = sm.read_memories("long_term/personal_context.md")
        assert len(current) == 1
        assert current[0].id == "new1"

        # Old entry in archive
        archived = sm.read_memories("archive/personal_context.md")
        assert len(archived) == 1
        assert archived[0].id == "old1"


class TestShortTermWrite:
    def test_write_short_term_entry(self, storage_path):
        sm = StorageManager(storage_path)
        sm.initialize()
        lm = LifecycleManager(sm)

        memory = Memory(
            id="s1",
            content="Has a deadline Friday",
            category="preferences",
            significance="low",
            created=datetime(2026, 2, 14, tzinfo=timezone.utc),
            source="Inferred",
        )
        lm.write_short_term(memory, session_date="2026-02-14")

        entries = sm.read_memories("short_term/session_2026-02-14.md")
        assert len(entries) == 1
        assert entries[0].id == "s1"
```

**Step 2: Run test to verify it fails**

Run: `pytest tests/test_lifecycle.py -v`
Expected: FAIL — `ImportError: cannot import name 'LifecycleManager'`

**Step 3: Write minimal implementation**

`src/agent_memory/lifecycle.py`:

```python
from __future__ import annotations

from agent_memory.models import Memory, VALID_CATEGORIES
from agent_memory.storage import StorageManager


# Map categories to their long-term file paths
CATEGORY_FILES = {
    "preferences": "long_term/preferences.md",
    "personal_context": "long_term/personal_context.md",
}


class LifecycleManager:
    def __init__(self, storage: StorageManager):
        self._storage = storage

    def promote(self, memory: Memory) -> None:
        file_path = CATEGORY_FILES[memory.category]
        self._storage.append_memory(file_path, memory)
        self._storage.update_manifest()

    def update(self, old_memory: Memory, new_memory: Memory) -> None:
        file_path = CATEGORY_FILES[old_memory.category]
        self._storage.archive_memory(file_path, old_memory)
        self._storage.append_memory(file_path, new_memory)
        self._storage.update_manifest()

    def write_short_term(self, memory: Memory, session_date: str) -> None:
        file_path = f"short_term/session_{session_date}.md"
        self._storage.append_memory(file_path, memory)
```

**Step 4: Run test to verify it passes**

Run: `pytest tests/test_lifecycle.py -v`
Expected: All 4 tests PASS

**Step 5: Commit**

```bash
git add src/agent_memory/lifecycle.py tests/test_lifecycle.py
git commit -m "feat: add LifecycleManager for promote, update, and short-term write"
```

---

### Task 8: MemoryModule — Initialization and Search

**Files:**
- Create: `tests/test_module.py`
- Create: `src/agent_memory/module.py`

**Step 1: Write the failing tests**

`tests/test_module.py`:

```python
import json
from datetime import datetime, timezone

from agent_memory.module import MemoryModule
from agent_memory.models import Memory


class TestModuleInit:
    def test_init_creates_storage_structure(
        self, storage_path, mock_llm_client, mock_confirmation_callback
    ):
        module = MemoryModule(
            storage_path=storage_path,
            llm_client=mock_llm_client,
            confirmation_callback=mock_confirmation_callback,
        )
        from pathlib import Path

        base = Path(storage_path)
        assert base.exists()
        assert (base / "manifest.md").is_file()


class TestModuleSearch:
    def test_search_returns_matching_memories(
        self, storage_path, mock_llm_client, mock_confirmation_callback
    ):
        module = MemoryModule(
            storage_path=storage_path,
            llm_client=mock_llm_client,
            confirmation_callback=mock_confirmation_callback,
        )

        # Seed a long-term memory
        m = Memory(
            id="a1",
            content="User prefers email for reports",
            category="preferences",
            significance="high",
            created=datetime(2026, 2, 14, tzinfo=timezone.utc),
            source="test",
        )
        module._storage.write_memory("long_term/preferences.md", [m])
        module._storage.update_manifest()

        # LLM returns the matching ID
        mock_llm_client.responses.append(json.dumps(["a1"]))

        results = module.search("email preferences")
        assert len(results) == 1
        assert results[0].id == "a1"

    def test_search_returns_empty_for_no_matches(
        self, storage_path, mock_llm_client, mock_confirmation_callback
    ):
        module = MemoryModule(
            storage_path=storage_path,
            llm_client=mock_llm_client,
            confirmation_callback=mock_confirmation_callback,
        )

        mock_llm_client.responses.append("[]")

        results = module.search("something irrelevant")
        assert results == []

    def test_search_calls_llm_with_manifest_and_entries(
        self, storage_path, mock_confirmation_callback
    ):
        prompts_received = []

        def tracking_llm(prompt: str) -> str:
            prompts_received.append(prompt)
            return "[]"

        module = MemoryModule(
            storage_path=storage_path,
            llm_client=tracking_llm,
            confirmation_callback=mock_confirmation_callback,
        )

        m = Memory(
            id="a1",
            content="Prefers dark mode",
            category="preferences",
            significance="medium",
            created=datetime(2026, 2, 14, tzinfo=timezone.utc),
            source="test",
        )
        module._storage.write_memory("long_term/preferences.md", [m])
        module._storage.update_manifest()

        module.search("dark mode")
        assert len(prompts_received) == 1
        assert "dark mode" in prompts_received[0]
        assert "Prefers dark mode" in prompts_received[0]
```

**Step 2: Run test to verify it fails**

Run: `pytest tests/test_module.py -v`
Expected: FAIL — `ImportError: cannot import name 'MemoryModule'`

**Step 3: Write minimal implementation**

`src/agent_memory/module.py`:

```python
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
```

Update `src/agent_memory/__init__.py`:

```python
from agent_memory.models import Memory, MemoryAction, Message
from agent_memory.module import MemoryModule
```

**Step 4: Run test to verify it passes**

Run: `pytest tests/test_module.py -v`
Expected: All 4 tests PASS

**Step 5: Commit**

```bash
git add src/agent_memory/module.py src/agent_memory/__init__.py tests/test_module.py
git commit -m "feat: add MemoryModule with search"
```

---

### Task 9: MemoryModule — Ingest

**Files:**
- Modify: `tests/test_module.py`
- Modify: `src/agent_memory/module.py`

**Step 1: Write the failing tests**

Append to `tests/test_module.py`:

```python
from agent_memory.models import MemoryAction


class TestModuleIngest:
    def test_ingest_stores_low_significance_as_short_term(
        self, storage_path, mock_llm_client, mock_confirmation_callback
    ):
        module = MemoryModule(
            storage_path=storage_path,
            llm_client=mock_llm_client,
            confirmation_callback=mock_confirmation_callback,
        )

        mock_llm_client.responses.append(json.dumps([
            {
                "content": "Has a meeting Friday",
                "category": "personal_context",
                "significance": "low",
                "source": "Inferred from conversation",
                "contradicts_memory_id": None,
            }
        ]))

        conversation = [
            {"role": "user", "content": "I have a meeting Friday"},
        ]
        result = module.ingest(conversation)

        assert result.short_term_count == 1
        assert result.promoted_count == 0
        assert len(mock_confirmation_callback.calls) == 0

    def test_ingest_high_significance_triggers_confirmation(
        self, storage_path, mock_llm_client, mock_confirmation_callback
    ):
        module = MemoryModule(
            storage_path=storage_path,
            llm_client=mock_llm_client,
            confirmation_callback=mock_confirmation_callback,
        )

        mock_llm_client.responses.append(json.dumps([
            {
                "content": "User just moved to Denver",
                "category": "personal_context",
                "significance": "high",
                "source": "User explicitly stated",
                "contradicts_memory_id": None,
            }
        ]))

        conversation = [
            {"role": "user", "content": "I just moved to Denver"},
        ]
        result = module.ingest(conversation)

        assert len(mock_confirmation_callback.calls) == 1
        action = mock_confirmation_callback.calls[0]
        assert action.type == "promote"
        assert "Denver" in action.memory.content

    def test_ingest_promoted_memory_written_to_long_term(
        self, storage_path, mock_llm_client, mock_confirmation_callback
    ):
        module = MemoryModule(
            storage_path=storage_path,
            llm_client=mock_llm_client,
            confirmation_callback=mock_confirmation_callback,
        )

        mock_llm_client.responses.append(json.dumps([
            {
                "content": "Prefers concise answers",
                "category": "preferences",
                "significance": "high",
                "source": "User explicitly stated",
                "contradicts_memory_id": None,
            }
        ]))

        result = module.ingest([{"role": "user", "content": "Keep it brief please"}])

        entries = module._storage.read_memories("long_term/preferences.md")
        assert len(entries) == 1
        assert "concise" in entries[0].content

    def test_ingest_declined_promotion_stays_short_term(
        self, storage_path, mock_llm_client
    ):
        decline_calls = []

        def decline_callback(action) -> bool:
            decline_calls.append(action)
            return False

        module = MemoryModule(
            storage_path=storage_path,
            llm_client=mock_llm_client,
            confirmation_callback=decline_callback,
        )

        mock_llm_client.responses.append(json.dumps([
            {
                "content": "Works at Acme Corp",
                "category": "personal_context",
                "significance": "high",
                "source": "User explicitly stated",
                "contradicts_memory_id": None,
            }
        ]))

        result = module.ingest([{"role": "user", "content": "I work at Acme Corp"}])

        assert result.promoted_count == 0
        long_term = module._storage.read_all_long_term()
        assert len(long_term) == 0

    def test_ingest_contradiction_triggers_update_confirmation(
        self, storage_path, mock_llm_client, mock_confirmation_callback
    ):
        module = MemoryModule(
            storage_path=storage_path,
            llm_client=mock_llm_client,
            confirmation_callback=mock_confirmation_callback,
        )

        # Seed existing memory
        from datetime import datetime, timezone

        old = Memory(
            id="old1",
            content="Lives in Portland",
            category="personal_context",
            significance="high",
            created=datetime(2026, 1, 1, tzinfo=timezone.utc),
            source="test",
        )
        module._storage.write_memory("long_term/personal_context.md", [old])
        module._storage.update_manifest()

        mock_llm_client.responses.append(json.dumps([
            {
                "content": "Lives in Denver",
                "category": "personal_context",
                "significance": "high",
                "source": "User explicitly stated",
                "contradicts_memory_id": "old1",
            }
        ]))

        result = module.ingest([
            {"role": "user", "content": "I moved to Denver last month"},
        ])

        assert len(mock_confirmation_callback.calls) == 1
        action = mock_confirmation_callback.calls[0]
        assert action.type == "update"
        assert action.old_memory.id == "old1"
        assert "Denver" in action.memory.content

    def test_ingest_returns_result_summary(
        self, storage_path, mock_llm_client, mock_confirmation_callback
    ):
        module = MemoryModule(
            storage_path=storage_path,
            llm_client=mock_llm_client,
            confirmation_callback=mock_confirmation_callback,
        )

        mock_llm_client.responses.append(json.dumps([
            {
                "content": "Prefers dark mode",
                "category": "preferences",
                "significance": "high",
                "source": "User explicitly stated",
                "contradicts_memory_id": None,
            },
            {
                "content": "Mentioned a deadline",
                "category": "preferences",
                "significance": "low",
                "source": "Inferred from conversation",
                "contradicts_memory_id": None,
            },
        ]))

        result = module.ingest([{"role": "user", "content": "test"}])

        assert result.short_term_count == 2  # all go to short-term
        assert result.promoted_count == 1     # one was high and confirmed
        assert result.updated_count == 0
```

**Step 2: Run test to verify it fails**

Run: `pytest tests/test_module.py::TestModuleIngest -v`
Expected: FAIL — `AttributeError: 'MemoryModule' object has no attribute 'ingest'`

**Step 3: Write minimal implementation**

Add `IngestResult` to `src/agent_memory/models.py`:

```python
@dataclass(frozen=True)
class IngestResult:
    short_term_count: int
    promoted_count: int
    updated_count: int
```

Add ingest method to `src/agent_memory/module.py`:

```python
import uuid
from datetime import datetime, timezone

from agent_memory.models import Memory, MemoryAction, IngestResult
```

```python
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
                    reason=f"High-significance memory extracted from conversation",
                )
                if self._confirmation(action):
                    self._lifecycle.promote(memory)
                    promoted_count += 1

        return IngestResult(
            short_term_count=short_term_count,
            promoted_count=promoted_count,
            updated_count=updated_count,
        )
```

Update `src/agent_memory/__init__.py`:

```python
from agent_memory.models import Memory, MemoryAction, Message, IngestResult
from agent_memory.module import MemoryModule
```

**Step 4: Run test to verify it passes**

Run: `pytest tests/test_module.py -v`
Expected: All 10 tests PASS

**Step 5: Commit**

```bash
git add src/agent_memory/ tests/test_module.py
git commit -m "feat: add MemoryModule.ingest with promotion and contradiction handling"
```

---

### Task 10: Integration Test — Full Round Trip

**Files:**
- Create: `tests/test_integration.py`

**Step 1: Write the integration test**

`tests/test_integration.py`:

```python
import json
from datetime import datetime, timezone

from agent_memory.module import MemoryModule
from agent_memory.models import Memory


class TestFullRoundTrip:
    def test_ingest_then_search(
        self, storage_path, mock_confirmation_callback
    ):
        """Ingest a conversation, then search for the stored memory."""
        llm_responses = []

        def llm_client(prompt: str) -> str:
            return llm_responses.pop(0)

        # Response for ingest: extract one high-significance memory
        llm_responses.append(json.dumps([
            {
                "content": "User prefers all reports delivered via email",
                "category": "preferences",
                "significance": "high",
                "source": "User explicitly stated",
                "contradicts_memory_id": None,
            }
        ]))

        module = MemoryModule(
            storage_path=storage_path,
            llm_client=llm_client,
            confirmation_callback=mock_confirmation_callback,
        )

        # Ingest
        result = module.ingest([
            {"role": "user", "content": "Always send me reports by email, not in chat"},
            {"role": "assistant", "content": "Got it, I'll email all reports to you."},
        ])
        assert result.promoted_count == 1

        # Response for search: return the memory ID
        # We need to find the ID that was generated
        long_term = module._storage.read_all_long_term()
        assert len(long_term) == 1
        memory_id = long_term[0].id

        llm_responses.append(json.dumps([memory_id]))

        # Search
        results = module.search("how does user want reports?")
        assert len(results) == 1
        assert "email" in results[0].content

    def test_ingest_contradiction_updates_memory(
        self, storage_path, mock_confirmation_callback
    ):
        """Existing memory gets updated when contradicted."""
        llm_responses = []

        def llm_client(prompt: str) -> str:
            return llm_responses.pop(0)

        module = MemoryModule(
            storage_path=storage_path,
            llm_client=llm_client,
            confirmation_callback=mock_confirmation_callback,
        )

        # Seed an existing memory
        old = Memory(
            id="loc1",
            content="Lives in Portland",
            category="personal_context",
            significance="high",
            created=datetime(2026, 1, 1, tzinfo=timezone.utc),
            source="Previous conversation",
        )
        module._storage.write_memory("long_term/personal_context.md", [old])
        module._storage.update_manifest()

        # Ingest with contradiction
        llm_responses.append(json.dumps([
            {
                "content": "Lives in Denver",
                "category": "personal_context",
                "significance": "high",
                "source": "User explicitly stated",
                "contradicts_memory_id": "loc1",
            }
        ]))

        result = module.ingest([
            {"role": "user", "content": "I moved to Denver last month"},
        ])
        assert result.updated_count == 1

        # Verify current state
        current = module._storage.read_memories("long_term/personal_context.md")
        assert len(current) == 1
        assert "Denver" in current[0].content
        assert current[0].supersedes == "loc1"

        # Verify old memory archived
        archived = module._storage.read_memories("archive/personal_context.md")
        assert len(archived) == 1
        assert archived[0].id == "loc1"

    def test_declined_promotion_does_not_pollute_long_term(self, storage_path):
        """When user declines, nothing reaches long-term storage."""
        llm_responses = []

        def llm_client(prompt: str) -> str:
            return llm_responses.pop(0)

        def decline_all(action) -> bool:
            return False

        module = MemoryModule(
            storage_path=storage_path,
            llm_client=llm_client,
            confirmation_callback=decline_all,
        )

        llm_responses.append(json.dumps([
            {
                "content": "Works at Acme Corp",
                "category": "personal_context",
                "significance": "high",
                "source": "User explicitly stated",
                "contradicts_memory_id": None,
            }
        ]))

        result = module.ingest([
            {"role": "user", "content": "I work at Acme Corp"},
        ])

        assert result.promoted_count == 0
        assert module._storage.read_all_long_term() == []
```

**Step 2: Run to verify it passes**

Run: `pytest tests/test_integration.py -v`
Expected: All 3 tests PASS

**Step 3: Run full test suite**

Run: `pytest -v`
Expected: All tests PASS (should be ~24 tests total)

**Step 4: Commit**

```bash
git add tests/test_integration.py
git commit -m "test: add integration tests for full memory round trip"
```

---

### Task 11: Documentation

**Files:**
- Create: `README.md`
- Modify: `docs/plans/2026-02-14-memory-module-design.md` (no changes needed, already written)

**Step 1: Write README.md**

```markdown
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
```

**Step 2: Commit**

```bash
git add README.md
git commit -m "docs: add README with usage examples"
```

---

Plan complete and saved to `docs/plans/2026-02-14-memory-module-implementation.md`. Two execution options:

**1. Subagent-Driven (this session)** — I dispatch fresh subagent per task, review between tasks, fast iteration

**2. Parallel Session (separate)** — Open new session with executing-plans, batch execution with checkpoints

Which approach?
