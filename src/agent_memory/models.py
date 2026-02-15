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


@dataclass(frozen=True)
class IngestResult:
    short_term_count: int
    promoted_count: int
    updated_count: int


# Type alias for conversation messages
Message = dict  # keys: "role", "content"
