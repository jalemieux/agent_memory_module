# AI-Optimized Documentation Design

## Problem
Create documentation optimized for LLM consumption — maximizing information density and minimizing tokens wasted on prose, formatting, or human-readability concerns.

## Approach: Structured Multi-File Split

Three files, each optimized for a different AI workflow:

| File | Purpose | When AI reads it |
|------|---------|-----------------|
| `docs/AI.md` | Architecture map — component graph, data flows, file locations, signatures | Always |
| `docs/AI-PATTERNS.md` | Recipes — how to add features, extend behavior, test patterns | Adding/modifying code |
| `docs/AI-CONSTRAINTS.md` | Rules — invariants, breaking change risks, validation, edge cases | Modifying behavior or debugging |

Plus `CLAUDE.md` at root linking all three.

## Format Principles

- No prose paragraphs — tables, code blocks, adjacency lists, pseudocode only
- Invariants as assertions: `ASSERT: X ∈ {a, b, c}`
- Breaking changes as conditionals: `IF YOU CHANGE X: THEN Y breaks`
- Data flows as numbered pseudocode steps, not ASCII diagrams
- Recipes as ordered step lists with exact file:line references
- Concrete JSON examples over schema descriptions

## Files Created

- `CLAUDE.md` — entry point, links to all three docs
- `docs/AI.md` — architecture map
- `docs/AI-PATTERNS.md` — extension recipes
- `docs/AI-CONSTRAINTS.md` — rules and gotchas
