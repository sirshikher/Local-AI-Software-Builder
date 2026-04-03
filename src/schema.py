"""
schema.py — Structured data contracts for the agent pipeline.

These TypedDicts define the strict JSON schema that the Architect agent
must produce and the Developer agent consumes. Using typed contracts
instead of free-text removes ambiguity and makes the pipeline deterministic.

SINGLE_FILE_MODE=true  → mode="single", only `filename` + `functions` used
SINGLE_FILE_MODE=false → mode="multi",  only `files` list used
"""
from typing import TypedDict


class FunctionSpec(TypedDict):
    """A single function the developer must implement."""
    name: str           # e.g. "create_note"
    description: str    # e.g. "Adds a new note to the notes list"


class FileSpec(TypedDict):
    """One output file in multi-file mode."""
    filename: str                    # e.g. "main.py"
    description: str                 # What this file is responsible for
    functions: list[FunctionSpec]    # Functions to implement inside this file


class ArchitecturePlan(TypedDict):
    """
    The central contract passed from Architect → Developer.

    Both modes share this schema so the validator and downstream
    code have a single type to reason about.
    """
    project: str           # The original user goal
    mode: str              # "single" | "multi"

    # ── Single-file mode fields ──────────────────────────────────────────
    filename: str          # Always "main.py" in single mode
    functions: list[FunctionSpec]   # Max 6 — all go inside filename
    cli_args: list[str]             # e.g. ["--create", "--list", "--delete"]
    requirements: list[str]         # pip packages needed, e.g. ["requests"]

    # ── Multi-file mode fields ───────────────────────────────────────────
    files: list[FileSpec]  # Max 5 files; used only when mode="multi"


# ── Schema template strings for prompts ─────────────────────────────────────
# Injected into architect task so the model knows exactly what to output.

SINGLE_FILE_SCHEMA_EXAMPLE = """\
{
  "project": "<user goal>",
  "mode": "single",
  "filename": "main.py",
  "functions": [
    {"name": "main", "description": "Entry point, parses CLI args"},
    {"name": "create_note", "description": "Creates and stores a note"}
  ],
  "cli_args": ["--create", "--list", "--delete"],
  "requirements": [],
  "files": []
}"""

MULTI_FILE_SCHEMA_EXAMPLE = """\
{
  "project": "<user goal>",
  "mode": "multi",
  "filename": "main.py",
  "functions": [],
  "cli_args": [],
  "requirements": [],
  "files": [
    {
      "filename": "main.py",
      "description": "CLI entry point",
      "functions": [{"name": "main", "description": "Entry point"}]
    },
    {
      "filename": "db.py",
      "description": "SQLite persistence layer",
      "functions": [{"name": "save", "description": "Saves a record"}]
    }
  ]
}"""
