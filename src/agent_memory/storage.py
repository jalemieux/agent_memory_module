from __future__ import annotations

import re
from datetime import datetime, timezone
from pathlib import Path

from agent_memory.models import Memory, VALID_CATEGORIES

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
        category = self._category_from_path(relative_path)
        return self._parse_entries(path.read_text(), category)

    def read_all_long_term(self) -> list[Memory]:
        long_term_dir = self._base / "long_term"
        if not long_term_dir.exists():
            return []
        memories = []
        for md_file in sorted(long_term_dir.glob("*.md")):
            category = md_file.stem
            memories.extend(self._parse_entries(md_file.read_text(), category))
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

    def _category_from_path(self, relative_path: str) -> str:
        stem = Path(relative_path).stem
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
                    session = md_file.stem.replace("session_", "")
                    lines.append(
                        f"| short_term/{md_file.name} | {session} | {len(entries)} | |"
                    )
        lines.append("")

        (self._base / "manifest.md").write_text("\n".join(lines))

    def archive_memory(self, relative_path: str, memory: Memory) -> None:
        category = self._category_from_path(relative_path)
        entries = self._parse_entries(
            (self._base / relative_path).read_text(), category
        )
        remaining = [e for e in entries if e.id != memory.id]
        archived_entry = next((e for e in entries if e.id == memory.id), None)

        if remaining:
            self.write_memory(relative_path, remaining)
        else:
            (self._base / relative_path).write_text("")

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
