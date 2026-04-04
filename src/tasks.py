"""
tasks.py — Task factory for the builder pipeline.

Key change from v1:
  create_tasks() now accepts an optional validated ArchitecturePlan. When
  provided, the developer task receives the plan as structured JSON instead
  of depending on the architect's raw free-text output. This makes the
  Architect → Developer handoff deterministic.

Usage:
    # Phase 1: architect only (no plan yet)
    architect_task = create_architect_task(goal, single_file_mode)

    # Phase 2: developer onwards (plan injected)
    dev_task, tester_task, doc_task = create_dev_tasks(goal, plan)
"""
import json
from crewai import Task

from agents.agents_architect import architect
from agents.agents_developer import developer
from agents.agents_tester import tester
from agents.agents_documenter import documenter
from schema import SINGLE_FILE_SCHEMA_EXAMPLE, MULTI_FILE_SCHEMA_EXAMPLE, ArchitecturePlan


# ── Architect task ───────────────────────────────────────────────────────────

def create_architect_task(build_goal: str, single_file: bool) -> Task:
    """
    Create the architect task with a mode-appropriate JSON schema prompt.
    The architect must return ONLY a JSON object — no prose, no markdown.
    """
    if single_file:
        mode_instruction = (
            "MODE: single-file\n"
            "Set mode='single'. ALL code goes in ONE file (main.py).\n"
            "DO NOT list multiple files.\n\n"
            f"Output EXACTLY this JSON structure (fill in values):\n{SINGLE_FILE_SCHEMA_EXAMPLE}"
        )
    else:
        mode_instruction = (
            "MODE: multi-file\n"
            "Set mode='multi'. Split code into logical files.\n"
            "Maximum 5 files. Each file max 6 functions.\n\n"
            f"Output EXACTLY this JSON structure (fill in values):\n{MULTI_FILE_SCHEMA_EXAMPLE}"
        )

    return Task(
        description=f"""
You are designing the architecture for this project:

PROJECT: {build_goal}

{mode_instruction}

RULES:
1. Return ONLY the JSON object. Nothing else.
2. No markdown fences (no ```json). No explanations. No prose.
3. All string values must use only ASCII characters.
4. Your response must be parseable by Python's json.loads().
5. The project MUST be implemented in Python. NEVER use Node.js, Express, etc. Use a Python web framework (like Flask) for any HTML/web apps.
6. You MUST set "app_type" to "web" if this is a web, HTTP, server, or HTML app. Set it to "cli" for terminal tools.
""",
        expected_output=(
            "A single valid JSON object matching the ArchitecturePlan schema. "
            "No markdown, no explanations — just JSON."
        ),
        agent=architect,
    )


# ── Developer / Tester / Documenter tasks ────────────────────────────────────

def create_dev_tasks(
    build_goal: str,
    plan: ArchitecturePlan,
) -> tuple[Task, Task, Task]:
    """
    Create the developer, tester, and documenter tasks.
    The validated plan is serialised to JSON and injected directly into the
    developer task description — eliminating the free-text dependency on the
    architect's raw output.
    """
    plan_json = json.dumps(plan, indent=2)

    # ── Build a human-readable file/function checklist from the plan ─────────
    if plan["mode"] == "single":
        fn_list = "\n".join(
            f"    - {fn['name']}: {fn['description']}"
            for fn in plan["functions"]
        )
        req_str = ', '.join(plan['requirements']) if plan['requirements'] else 'none (stdlib only)'
        
        type_instruction = (
            "  - APP TYPE: WEB. You must build a web server (e.g., using Flask). Do NOT use argparse or write a terminal script.\n"
            if plan['app_type'] == 'web' else
            "  - APP TYPE: CLI. You must build a command-line script (e.g., using argparse). Do not run a web server.\n"
        )
        
        files_instruction = (
            f"Write TWO files:\n"
            f"\n"
            f"FILE 1: {plan['filename']}\n"
            f"  - Must contain these functions:\n{fn_list}\n"
            f"{type_instruction}"
            f"\n"
            f"FILE 2: requirements.txt\n"
            f"  - List every third-party pip package imported in {plan['filename']}.\n"
            f"  - Based on plan requirements: {req_str}\n"
            f"  - One package per line. No version pins needed. Leave empty if stdlib only.\n"
        )
        expected_files = [plan["filename"], "requirements.txt"]
    else:
        file_blocks = []
        for f in plan["files"]:
            fns = "\n".join(
                f"      - {fn['name']}: {fn['description']}"
                for fn in f["functions"]
            )
            file_blocks.append(f"  {f['filename']} ({f['description']}):\n{fns}")
        req_str = ', '.join(plan['requirements']) if plan['requirements'] else 'none'
        files_instruction = (
            "Write these files:\n" + "\n".join(file_blocks) +
            f"\n\nALSO write requirements.txt listing all pip packages: {req_str}"
        )
        expected_files = [f["filename"] for f in plan["files"]] + ["requirements.txt"]

    developer_task = Task(
        description=f"""
You received this validated architecture plan (JSON):

{plan_json}

YOUR JOB:
{files_instruction}

STRICT RULES:
1. Call 'Write Code File' for EACH file listed above. No exceptions.
2. Code must be COMPLETE — no TODOs, no placeholders, no truncation.
3. Do NOT create files not listed in the plan (no utils.py, no helpers.py).
4. Do NOT use local imports between generated files (in single-file mode).
5. After writing all files, call 'List Output Files' to confirm.

Expected files to write: {expected_files}
""",
        expected_output=(
            f"All {len(expected_files)} file(s) written to output_app/ via 'Write Code File'. "
            "Confirmed with 'List Output Files'."
        ),
        agent=developer,
        # No `context` here — the plan is directly injected above,
        # NOT read from the architect's raw text output.
    )

    tester_task = Task(
        description="""
Test the application to ensure it actually runs without errors.

Steps (in order — do not skip any):
1. Call 'List Output Files' to confirm main.py and requirements.txt exist.
2. Call 'Install Requirements' to install all pip packages from requirements.txt.
3. Call 'Run Python File' with filename='main.py' and args='--help'.
4. If it fails with ModuleNotFoundError or ImportError:
   a. Call 'Read Code File' on main.py to find the bad import.
   b. Call 'Fix Code' to remove or replace the bad import with a stdlib alternative.
   c. Re-run step 2-3 until it succeeds.
5. Report success or the final error clearly.

Max 3 fix attempts.
""",
        expected_output="Confirmation that 'python main.py --help' ran without errors, or a clear final error report after 3 attempts.",
        agent=tester,
        context=[developer_task],
    )

    documenter_task = Task(
        description=f"""
Write a README.md for the project that was actually built.

PROJECT: {build_goal}

Steps:
1. Call 'List Output Files' to confirm which files exist.
2. Call 'Read Code File' on main.py to extract actual CLI args / usage.
3. Call 'Write Code File' with filename='README.md' including:
   - Project title and description
   - Requirements: pip install for {', '.join(plan['requirements']) or 'no third-party packages'}
   - Usage: exact CLI examples from reading the code (not guessed)
""",
        expected_output="README.md saved to output_app/ with accurate installation and usage instructions.",
        agent=documenter,
        context=[developer_task, tester_task],
    )

    return developer_task, tester_task, documenter_task


# ── Legacy convenience wrapper (used by any code that calls create_tasks) ────

def create_tasks(build_goal: str, plan: ArchitecturePlan | None = None, single_file: bool = True):
    """
    Backwards-compatible wrapper. Returns all four tasks.
    If plan is None, the developer task falls back to using architect context
    (old behaviour). Pass a validated plan to get structured injection.
    """
    architect_task = create_architect_task(build_goal, single_file)

    if plan is not None:
        developer_task, tester_task, documenter_task = create_dev_tasks(build_goal, plan)
    else:
        # Fallback: original context-based approach (no plan injection)
        developer_task = Task(
            description=f"""
Using the architecture plan above, write ALL the code files for this project.

PROJECT: {build_goal}

STRICT RULES:
1. For EVERY file in the FILES: list, call the 'Write Code File' tool.
2. Code must be complete — no truncation, no placeholders, no TODOs.
3. ALL code must go into main.py. No local imports between files.
4. After writing all files, call 'List Output Files' to confirm.
""",
            expected_output="All code files written to output_app/ using Write Code File.",
            agent=developer,
            context=[architect_task],
        )

        tester_task = Task(
            description="""
Test the application to ensure it runs without syntax or import errors.

Steps:
1. Call 'List Output Files' to see the main entry point (usually main.py).
2. Call 'Run Python File' with filename='main.py' and args='--help'.
3. If it crashes: call 'Read Code File' then 'Fix Code' to repair it.
4. Re-run with '--help' until it prints usage successfully.
""",
            expected_output="Test results confirming 'python main.py --help' executed successfully.",
            agent=tester,
            context=[developer_task],
        )

        documenter_task = Task(
            description=f"""
Write a README.md for the project that was actually built.

PROJECT: {build_goal}

Steps:
1. Call 'List Output Files' to see exactly which files were created.
2. Call 'Read Code File' on the main .py file to see its argparse commands.
3. Write README.md (call 'Write Code File' with filename='README.md').
""",
            expected_output="README.md saved to output_app/ accurately reflecting the actual built project.",
            agent=documenter,
            context=[developer_task, tester_task],
        )

    return architect_task, developer_task, tester_task, documenter_task
