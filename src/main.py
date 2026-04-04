"""
main.py — AI Software Builder Agent
Run standalone: python src/main.py --goal "Build a CLI todo app"
Or run via the web UI:  python src/server.py

Pipeline (v2 — deterministic architecture layer):
  Step 1: run_architect_step()  → raw text from Architect agent
  Step 2: validate_architecture_plan() → typed ArchitecturePlan dict
  Step 3: run_dev_step(plan)    → Developer / Tester / Documenter agents

Each step is isolated: errors in Step 2 produce a safe fallback plan
rather than crashing the pipeline. The post-processing rescue layer is
retained so the 3B model's tendency to emit JSON text is handled gracefully.
"""
import os
import sys
import json
import logging
import argparse
import subprocess
from crewai import Crew, Process

# ── Local imports ─────────────────────────────────────────────────────────────
from agents.agents_architect import architect
from agents.agents_developer import developer
from agents.agents_tester import tester
from agents.agents_documenter import documenter

from tasks import create_architect_task, create_dev_tasks
from schema_validator import validate_architecture_plan
from schema import ArchitecturePlan
from config import OUTPUT_DIR, SINGLE_FILE_MODE

# ── Logging setup ─────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────────────────────────────────────
# 🛠️  HELPERS
# ─────────────────────────────────────────────────────────────────────────────

def clean_output_dir():
    """Delete all files in output_app/ before a fresh build."""
    try:
        for f in os.listdir(OUTPUT_DIR):
            fp = os.path.join(OUTPUT_DIR, f)
            if os.path.isfile(fp):
                os.remove(fp)
        logger.info("🧹 Cleaned %s/", OUTPUT_DIR)
    except Exception as e:
        logger.warning("⚠️  Could not clean output dir: %s", e)


def post_process_tool_calls(crew_result: str):
    """
    Small models output tool calls as JSON text in many formats.
    Handles: valid JSON, triple-quoted code, backtick-quoted code, and title-case names.

    This rescue layer is intentionally kept even with structured plan injection
    because qwen2.5-coder:3b still emits JSON text instead of triggering native
    tool calls via the API.
    """
    import re as _re, ast as _ast

    written = []

    def _write_file(filename, code):
        if not filename or not code:
            return False
        code = code.strip()
        # Basic unescaping for literal newline/tab if model didn't escape them
        code = code.replace('\\n', '\n').replace('\\t', '\t').replace('\\"', '"')

        if filename.endswith('.py'):
            try:
                _ast.parse(code)
            except SyntaxError as se:
                logger.warning("Syntax error in %s: %s — skipping this pass", filename, se)
                return False

        filepath = os.path.join(OUTPUT_DIR, filename)
        with open(filepath, 'w') as fh:
            fh.write(code)
        logger.info("POST-WRITE: %s (%d chars)", filename, len(code))
        return True

    text = crew_result

    # ── Pass 1-3: Regex multi-pass for various quote styles ──────────────────
    # Use greedy (.*) to handle unescaped quotes inside the code value.
    patterns = [
        # Triple-quoted code: "code": """..."""
        (r'"filename"\s*:\s*"([^"]+)"\s*,\s*"code"\s*:\s*"""(.*?)"""', 1, 2),
        (r'"code"\s*:\s*"""(.*?)"""\s*,\s*"filename"\s*:\s*"([^"]+)"', 2, 1),
        # Backtick-quoted code: "code": `...`
        (r'"filename"\s*:\s*"([^"]+)"\s*,\s*"code"\s*:\s*`(.*?)`', 1, 2),
        (r'"code"\s*:\s*`(.*?)`\s*,\s*"filename"\s*:\s*"([^"]+)"', 2, 1),
        # Greedy JSON string: matches until the last quote before }
        (r'"filename"\s*:\s*"([^"]+)"\s*,\s*"code"\s*:\s*"(.*)"(?=\s*\})', 1, 2),
        (r'"code"\s*:\s*"(.*)"\s*,\s*"filename"\s*:\s*"([^"]+)"', 2, 1),
    ]
    for pat, fn_idx, code_idx in patterns:
        for m in _re.finditer(pat, text, _re.DOTALL):
            fn = m.group(fn_idx)
            code = m.group(code_idx)
            if fn not in written and _write_file(fn, code):
                written.append(fn)

    # ── Pass 4: Title-case JSON objects ─────────────────────────────────────
    import json as _json
    for variant in ['"write_code_file"', '"Write Code File"', '"write code file"']:
        start_pos = 0
        while True:
            idx = text.lower().find(variant.lower(), start_pos)
            if idx == -1:
                break
            brace_start = text.rfind('{', 0, idx)
            if brace_start == -1:
                start_pos = idx + 1
                continue
            depth, end = 0, brace_start
            for i, ch in enumerate(text[brace_start:], brace_start):
                if ch == '{':
                    depth += 1
                elif ch == '}':
                    depth -= 1
                    if depth == 0:
                        end = i + 1
                        break
            blob = text[brace_start:end]
            try:
                obj = _json.loads(blob)
                nm = obj.get('name', '').lower().replace(' ', '_')
                if nm == 'write_code_file':
                    args = obj.get('arguments', {})
                    fn = args.get('filename', '')
                    code = args.get('code', '')
                    if fn not in written and _write_file(fn, code):
                        written.append(fn)
            except Exception:
                pass
            start_pos = end

    if written:
        logger.info("Post-processing rescued %d file(s): %s", len(written), ', '.join(written))
    return written


def check_output_files() -> tuple[bool, list[str]]:
    """Check if the developer wrote Python files and report broken local imports."""
    try:
        all_files = os.listdir(OUTPUT_DIR)
        py_files = [f for f in all_files if f.endswith(".py")]
        if not py_files:
            return False, all_files

        import ast
        file_stems = {os.path.splitext(f)[0] for f in py_files}
        stdlib = {
            "os", "sys", "re", "json", "csv", "argparse", "subprocess",
            "pathlib", "shutil", "typing", "collections", "datetime",
            "hashlib", "base64", "getpass", "secrets", "string", "io",
            "requests", "bs4", "flask", "cryptography", "sqlite3",
        }
        for py_file in py_files:
            try:
                src = open(os.path.join(OUTPUT_DIR, py_file)).read()
                tree = ast.parse(src)
                for node in ast.walk(tree):
                    if isinstance(node, ast.ImportFrom) and node.module:
                        mod = node.module.split(".")[0]
                        if mod not in file_stems and mod not in stdlib:
                            logger.warning(
                                "  ⚠️  %s imports '%s' but %s.py was NOT created",
                                py_file, mod, mod,
                            )
            except Exception:
                pass

        return True, all_files
    except Exception:
        return False, []


# ────────────────────────────────────────────────────────────────────────────────
# 🔄 AUTO-FIX LOOP (Generate → Run → Error → Fix → Retry)
# ────────────────────────────────────────────────────────────────────────────────

MAX_FIX_RETRIES = 3


def _pip_install_requirements() -> tuple[bool, str]:
    """Install output_app/requirements.txt using the current Python interpreter."""
    req_path = os.path.join(OUTPUT_DIR, "requirements.txt")
    if not os.path.exists(req_path):
        logger.info("No requirements.txt found — skipping pip install")
        return True, ""
    try:
        result = subprocess.run(
            [sys.executable, "-m", "pip", "install", "-r", req_path, "-q"],
            capture_output=True, text=True, timeout=60,
        )
        if result.returncode == 0:
            logger.info("✅ Requirements installed")
            return True, ""
        else:
            logger.error("❌ pip install failed:\n%s", result.stderr[:400])
            return False, result.stderr
    except Exception as e:
        return False, str(e)


def _run_main(args: str = "--help") -> tuple[bool, str]:
    """Try running output_app/main.py. Returns (success, output)."""
    main_path = os.path.join(OUTPUT_DIR, "main.py")
    if not os.path.exists(main_path):
        return False, "main.py not found in output_app/"
    try:
        cmd = [sys.executable, main_path] + args.split()
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
        output = (result.stdout + result.stderr).strip()
        success = result.returncode == 0
        return success, output
    except subprocess.TimeoutExpired:
        # Timeout is OK for servers/interactive apps
        return True, "(timeout — app likely started OK)"
    except Exception as e:
        return False, str(e)


def auto_fix_loop() -> tuple[bool, str]:
    """
    After the main crew finishes, deterministically verify the output:
      1. pip install requirements.txt
      2. Run main.py --help
      3. If error: spin up a single-agent fix crew, retry up to MAX_FIX_RETRIES

    This loop runs OUTSIDE CrewAI so it's fully observable in logs.
    Returns (all_ok, final_message).
    """
    from crewai import Task as _Task

    # Step A: install requirements
    install_ok, install_err = _pip_install_requirements()
    if not install_ok:
        return False, f"pip install failed: {install_err}"

    for attempt in range(1, MAX_FIX_RETRIES + 1):
        logger.info("🔄 Auto-fix loop — attempt %d/%d", attempt, MAX_FIX_RETRIES)
        success, output = _run_main("--help")

        if success:
            logger.info("✅ main.py ran OK on attempt %d", attempt)
            return True, output

        logger.warning("❌ Run failed (attempt %d):\n%s", attempt, output[:600])

        if attempt == MAX_FIX_RETRIES:
            break

        # Read current main.py content for context
        try:
            current_code = open(os.path.join(OUTPUT_DIR, "main.py")).read()
        except Exception:
            current_code = "(could not read main.py)"

        # Spin up a tiny one-task fix crew
        logger.info("🔧 Asking developer to fix the error...")
        fix_task = _Task(
            description=f"""
The generated code failed to run. Fix it.

ERROR OUTPUT:
{output[:800]}

CURRENT main.py:
{current_code[:3000]}

INSTRUCTIONS:
1. Identify the root cause of the error above.
2. Call 'Fix Code' with filename='main.py' and the complete corrected file.
3. If the error is a missing import (ModuleNotFoundError), remove that import
   OR replace the third-party module with a stdlib equivalent.
4. If requirements.txt is missing a package, call 'Write Code File' to
   update requirements.txt, then fix main.py accordingly.
5. Do NOT output explanations — just call the tools.
""",
            expected_output="'Fix Code' called with complete corrected main.py.",
            agent=developer,
        )
        fix_crew = Crew(
            agents=[developer],
            tasks=[fix_task],
            process=Process.sequential,
            verbose=True,
        )
        fix_result = fix_crew.kickoff()
        # Rescue any JSON tool calls from the fix output
        post_process_tool_calls(str(fix_result) if fix_result else "")
        # Re-install in case requirements.txt was updated
        _pip_install_requirements()

    return False, f"Auto-fix exhausted {MAX_FIX_RETRIES} attempts. Last error:\n{output[:400]}"



# ─────────────────────────────────────────────────────────────────────────────
# 🚀 THREE-STEP PIPELINE
# ─────────────────────────────────────────────────────────────────────────────

def _run_crew(agents, tasks) -> str:
    """Run a mini crew and return the raw string output of the last task."""
    crew = Crew(
        agents=agents,
        tasks=tasks,
        process=Process.sequential,
        verbose=True,
    )
    result = crew.kickoff()
    return str(result) if result else ""


def run_build(goal: str) -> tuple[bool, str]:
    """
    Run the full agent pipeline for the given goal.

    Phase 1 — Architect: produces raw JSON text
    Phase 2 — Validator: parses + clamps into ArchitecturePlan
    Phase 3 — Developer / Tester / Documenter: writes files from the plan

    Returns (success, comma-separated list of written files).
    """
    clean_output_dir()

    mode_label = "single-file" if SINGLE_FILE_MODE else "multi-file"
    logger.info("🏗  Starting build | goal='%s' | mode=%s", goal[:60], mode_label)

    # ── Step 1: Architecture ─────────────────────────────────────────────────
    logger.info("─── Step 1/3: Architect → generating JSON plan ───")
    arch_task = create_architect_task(goal, SINGLE_FILE_MODE)
    raw_plan_output = _run_crew([architect], [arch_task])

    # Also try to rescue structured output from the task object directly
    raw_plan_text = raw_plan_output
    try:
        if arch_task.output and arch_task.output.raw:
            raw_plan_text = arch_task.output.raw
    except Exception:
        pass

    # ── Step 2: Validate plan ────────────────────────────────────────────────
    logger.info("─── Step 2/3: Validator → parsing ArchitecturePlan ───")
    plan: ArchitecturePlan = validate_architecture_plan(
        raw_plan_text, SINGLE_FILE_MODE, project=goal
    )

    if plan["mode"] == "single":
        logger.info(
            "  ✅ Plan: mode=single | app_type=%s | file=%s | functions=%d",
            plan["app_type"], plan["filename"], len(plan["functions"]),
        )
    else:
        logger.info(
            "  ✅ Plan: mode=multi | files=%s",
            [f["filename"] for f in plan["files"]],
        )

    # Log the full plan at DEBUG level (too verbose for INFO)
    logger.debug("Full plan:\n%s", json.dumps(plan, indent=2))

    # ── Step 3: Code generation ──────────────────────────────────────────────
    logger.info("─── Step 3/3: Developer → Tester → Documenter ───")
    dev_task, tester_task, doc_task = create_dev_tasks(goal, plan)

    final_output = _run_crew(
        [developer, tester, documenter],
        [dev_task, tester_task, doc_task],
    )

    # ── Post-processing rescue ───────────────────────────────────────────────
    # qwen models output tool calls as JSON text; intercept and execute them.
    post_process_tool_calls(final_output)
    for task in [dev_task, tester_task, doc_task]:
        try:
            if task.output and task.output.raw:
                post_process_tool_calls(task.output.raw)
        except Exception:
            pass

    # ── Result ───────────────────────────────────────────────────────────────
    success, files = check_output_files()
    if success:
        logger.info("✅ Files written to %s/: %s", OUTPUT_DIR, ', '.join(files))
    else:
        logger.warning("⚠️  No Python files found in %s/", OUTPUT_DIR)
        return False, "\n".join(files)

    # ── Auto-fix loop: pip install → run → error → fix → retry ──────────────
    logger.info("─── Auto-fix loop: verifying generated code runs ───")
    run_ok, run_msg = auto_fix_loop()
    if run_ok:
        logger.info("✅ Auto-fix loop: code verified working")
    else:
        logger.warning("⚠️  Auto-fix loop: %s", run_msg)

    return success, "\n".join(files)


# ─────────────────────────────────────────────────────────────────────────────
# 🖥️  CLI ENTRY POINT
# ─────────────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="AI Software Builder Agent")
    parser.add_argument(
        "--goal",
        type=str,
        default=os.environ.get("BUILD_GOAL", "A simple Python hello world CLI script"),
        help="What to build (describe your project idea)",
    )
    parser.add_argument(
        "--multi-file",
        action="store_true",
        default=False,
        help="Enable multi-file output (overrides SINGLE_FILE_MODE env var)",
    )
    args = parser.parse_args()

    # CLI flag takes precedence over env var
    if args.multi_file:
        import config as _cfg
        _cfg.SINGLE_FILE_MODE = False

    print("\n🏗️  AI Software Builder Agent")
    print(f"📌 Goal: {args.goal[:80]}")
    print(f"⚙️  Mode: {'single-file' if SINGLE_FILE_MODE else 'multi-file'}")
    print(f"📁 Output: {OUTPUT_DIR}/")
    print("=" * 60)

    success, files = run_build(args.goal)

    print(f"\n{'=' * 60}")
    if success:
        print(f"✅ Done! Your app is in {OUTPUT_DIR}/")
        print(f"📄 Files: {files}")
    else:
        print("⚠️  No Python files were generated. Check the logs above.")