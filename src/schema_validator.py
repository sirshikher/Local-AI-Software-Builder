"""
schema_validator.py — Parse and validate the Architect agent's JSON output.

Why this exists:
  Small models (3B params) often emit JSON surrounded by prose, markdown
  fences, or with minor formatting errors. This module extracts the first
  valid JSON object from raw text, maps it onto ArchitecturePlan, enforces
  field limits, and provides a safe fallback so the pipeline never crashes
  due to a bad plan.

Public API:
    validate_architecture_plan(raw: str, single_file: bool) -> ArchitecturePlan
"""
import json
import re
import logging
from schema import ArchitecturePlan, FunctionSpec, FileSpec

logger = logging.getLogger(__name__)

# ── Hard limits (keeps small models from over-engineering) ───────────────────
MAX_FUNCTIONS   = 6
MAX_FILES       = 5   # multi-file mode only
MAX_FUNCS_PER_FILE = 6


# ── JSON extraction ──────────────────────────────────────────────────────────

def _extract_json(text: str) -> dict | None:
    """
    Extract the first valid JSON object from a string using a brace-depth
    walker. More reliable than a simple regex because it handles nested
    objects and unescaped characters that confuse json.loads on first pass.
    """
    depth = 0
    start = None
    for i, ch in enumerate(text):
        if ch == '{':
            if depth == 0:
                start = i
            depth += 1
        elif ch == '}':
            depth -= 1
            if depth == 0 and start is not None:
                blob = text[start:i + 1]
                try:
                    return json.loads(blob)
                except json.JSONDecodeError:
                    # Try to fix common issues: trailing commas, unescaped quotes
                    cleaned = re.sub(r',\s*([}\]])', r'\1', blob)
                    try:
                        return json.loads(cleaned)
                    except json.JSONDecodeError:
                        start = None  # keep scanning for another { block
    return None


# ── Field coercers ───────────────────────────────────────────────────────────

def _coerce_function_list(raw: list, max_n: int) -> list[FunctionSpec]:
    """Normalise a list of raw function dicts into FunctionSpec, clamped to max_n."""
    result: list[FunctionSpec] = []
    for item in raw[:max_n]:
        if isinstance(item, dict):
            result.append(FunctionSpec(
                name=str(item.get("name", "unnamed_fn")),
                description=str(item.get("description", "")),
            ))
        elif isinstance(item, str):
            # Model sometimes returns bare strings instead of objects
            result.append(FunctionSpec(name=item, description=""))
    return result


def _coerce_file_list(raw: list) -> list[FileSpec]:
    """Normalise a list of raw file dicts into FileSpec, clamped to MAX_FILES."""
    result: list[FileSpec] = []
    for item in raw[:MAX_FILES]:
        if not isinstance(item, dict):
            continue
        result.append(FileSpec(
            filename=str(item.get("filename", "main.py")),
            description=str(item.get("description", "")),
            functions=_coerce_function_list(item.get("functions", []), MAX_FUNCS_PER_FILE),
        ))
    return result


# ── Fallback plan ────────────────────────────────────────────────────────────

def _fallback_plan(project: str, single_file: bool) -> ArchitecturePlan:
    """
    Return a minimal but valid plan when the model's output can't be parsed.
    This keeps the pipeline alive instead of crashing.
    """
    logger.warning("⚠️  Architect output could not be parsed — using fallback plan")
    mode = "single" if single_file else "multi"
    base_fns: list[FunctionSpec] = [
        {"name": "main", "description": "Entry point"},
        {"name": "run", "description": "Core logic"},
    ]
    return ArchitecturePlan(
        project=project,
        mode=mode,
        app_type="cli",
        filename="main.py",
        functions=base_fns,
        requirements=[],
        files=[FileSpec(filename="main.py", description="Main module", functions=base_fns)],
    )


# ── Public validator ─────────────────────────────────────────────────────────

def validate_architecture_plan(raw: str, single_file: bool, project: str = "") -> ArchitecturePlan:
    """
    Parse + validate the Architect agent's raw text output into an ArchitecturePlan.

    Args:
        raw:         The full text output from the architect task.
        single_file: Whether SINGLE_FILE_MODE is enabled.
        project:     The original build goal (used in fallback plan).

    Returns:
        A fully populated ArchitecturePlan with all required keys guaranteed.

    Never raises — always returns a usable plan.
    """
    raw_dict = _extract_json(raw)

    if raw_dict is None:
        logger.warning("No JSON found in architect output:\n%s", raw[:300])
        return _fallback_plan(project or raw[:60], single_file)

    logger.info("✅ Architect JSON extracted successfully")

    # ── Determine mode ───────────────────────────────────────────────────────
    # Honour the feature flag: even if the model set mode="multi", enforce
    # single-file when SINGLE_FILE_MODE=true.
    if single_file:
        mode = "single"
    else:
        mode = str(raw_dict.get("mode", "single")).lower()
        if mode not in ("single", "multi"):
            mode = "single"

    # ── Extract shared fields ────────────────────────────────────────────────
    detected_project = str(raw_dict.get("project", project or "unknown"))
    app_type = str(raw_dict.get("app_type", "cli")).lower()
    if "web" in app_type or "html" in app_type or "http" in app_type:
        app_type = "web"
    else:
        app_type = "cli"
    requirements = [str(r) for r in raw_dict.get("requirements", [])[:10]]

    # ── Single-file fields ───────────────────────────────────────────────────
    filename = "main.py"  # always forced to main.py in single mode for safety
    if not single_file:
        filename = str(raw_dict.get("filename", "main.py"))

    functions = _coerce_function_list(raw_dict.get("functions", []), MAX_FUNCTIONS)

    # ── Multi-file fields ────────────────────────────────────────────────────
    files = _coerce_file_list(raw_dict.get("files", []))
    if not files and mode == "multi":
        # Model didn't return a files list — synthesise one from single-file fields
        logger.warning("multi mode but no 'files' key — synthesising from single-file fields")
        files = [FileSpec(filename=filename, description="Main module", functions=functions)]

    plan = ArchitecturePlan(
        project=detected_project,
        mode=mode,
        app_type=app_type,
        filename=filename,
        functions=functions,
        requirements=requirements,
        files=files,
    )

    # ── Log the validated plan ───────────────────────────────────────────────
    if mode == "single":
        logger.info(
            "Plan validated [single]: app_type=%s, file=%s, functions=%d",
            plan["app_type"], plan["filename"], len(plan["functions"]),
        )
    else:
        logger.info(
            "Plan validated [multi]: app_type=%s, files=%s",
            plan["app_type"], [f["filename"] for f in plan["files"]],
        )

    return plan
