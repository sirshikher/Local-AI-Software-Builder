"""
main.py — AI Software Builder Agent
Run standalone: python src/main.py --goal "Build a CLI todo app"
Or run via the web UI:  python src/server.py
"""
import os
import argparse
from crewai import Crew, Process

# ─────────────────────────────────────────────
# 📦 Import agents and tasks from their modules
# ─────────────────────────────────────────────
from agents.agents_architect import architect
from agents.agents_developer import developer
from agents.agents_tester import tester
from agents.agents_documenter import documenter

from tasks import create_tasks
from config import OUTPUT_DIR


# ─────────────────────────────────────────────
# 🛠️ HELPERS
# ─────────────────────────────────────────────

def clean_output_dir():
    """Delete all files in output_app/ before a fresh build."""
    try:
        for f in os.listdir(OUTPUT_DIR):
            fp = os.path.join(OUTPUT_DIR, f)
            if os.path.isfile(fp):
                os.remove(fp)
        print(f"🧹 Cleaned {OUTPUT_DIR}/")
    except Exception as e:
        print(f"⚠️  Could not clean output dir: {e}")


def post_process_tool_calls(crew_result: str):
    """
    Small models output tool calls as JSON text in many formats.
    Handles: valid JSON, triple-quoted code, backtick-quoted code, and title-case names.
    """
    import json as _json, re as _re, ast as _ast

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
                print(f"WARNING  Syntax error in {filename}: {se} -- letting it fall through to pass 5 if needed")
                return False
        
        filepath = os.path.join(OUTPUT_DIR, filename)
        with open(filepath, 'w') as fh:
            fh.write(code)
        print(f"POST-WRITE: {filename} ({len(code)} chars)")
        return True

    text = crew_result

    # -- Pass 1-3: Regex multi-pass for various quote styles -- 
    # Use greedy (.*) to handle unescaped quotes inside the code
    patterns = [
        # Triple-quoted code: "code": """..."""
        (r'"filename"\s*:\s*"([^"]+)"\s*,\s*"code"\s*:\s*"""(.*?)"""', 1, 2),
        (r'"code"\s*:\s*"""(.*?)"""\s*,\s*"filename"\s*:\s*"([^"]+)"', 2, 1),
        # Backtick-quoted code: "code": `...`
        (r'"filename"\s*:\s*"([^"]+)"\s*,\s*"code"\s*:\s*`(.*?)`', 1, 2),
        (r'"code"\s*:\s*`(.*?)`\s*,\s*"filename"\s*:\s*"([^"]+)"', 2, 1),
        # Greedy JSON string: "code": "..." matching until the last quote before }
        # This handles unescaped " inside the code.
        (r'"filename"\s*:\s*"([^"]+)"\s*,\s*"code"\s*:\s*"(.*)"(?=\s*\})', 1, 2),
        (r'"code"\s*:\s*"(.*)"\s*,\s*"filename"\s*:\s*"([^"]+)"', 2, 1)
    ]

    for pat, fn_idx, code_idx in patterns:
        for m in _re.finditer(pat, text, _re.DOTALL):
            fn = m.group(fn_idx)
            code = m.group(code_idx)
            if fn not in written and _write_file(fn, code):
                written.append(fn)

    # -- Pass 4: Title-case JSON objects --
    # Find any {"name": "Write Code File", ...} blocks and try _json.loads
    # This caught by Pass 1 regex mostly, but let's be thorough.
    for variant in ['"write_code_file"', '"Write Code File"', '"write code file"']:
        start_pos = 0
        while True:
            idx = text.lower().find(variant.lower(), start_pos)
            if idx == -1: break
            brace_start = text.rfind('{', 0, idx)
            if brace_start == -1:
                start_pos = idx + 1
                continue
            depth, end = 0, brace_start
            for i, ch in enumerate(text[brace_start:], brace_start):
                if ch == '{': depth += 1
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
            except: pass
            start_pos = end

    if written:
        print(f"Post-processing rescued {len(written)} file(s): {', '.join(written)}")
    return written


def check_output_files() -> tuple[bool, list[str]]:
    """Check if the developer wrote Python files and report broken local imports."""
    try:
        all_files = os.listdir(OUTPUT_DIR)
        py_files = [f for f in all_files if f.endswith(".py")]
        if not py_files:
            return False, all_files

        # Scan each .py file for local imports that don't have a corresponding file
        import ast
        file_stems = {os.path.splitext(f)[0] for f in py_files}
        warnings = []
        for py_file in py_files:
            try:
                src = open(os.path.join(OUTPUT_DIR, py_file)).read()
                tree = ast.parse(src)
                for node in ast.walk(tree):
                    if isinstance(node, ast.ImportFrom) and node.module:
                        mod = node.module.split(".")[0]
                        if mod not in file_stems and mod not in {
                            "os", "sys", "re", "json", "csv",
                            "argparse", "subprocess", "pathlib", "shutil", "typing", "collections",
                            "datetime", "hashlib", "base64", "getpass", "secrets", "string", "io",
                            "requests", "bs4", "flask", "cryptography", "sqlite3",
                        }:
                            warnings.append(
                                f"  ⚠️  {py_file} imports '{mod}' but {mod}.py was NOT created"
                            )
            except Exception:
                pass

        for w in warnings:
            print(w)
        if warnings:
            print(
                "  💡 Tip: The developer didn't write all the files it promised to import.\n"
                "     Try rebuilding — the prompt now enforces a single main.py.\n"
            )

        return True, all_files
    except Exception:
        return False, []


def run_build(goal: str):
    """Run the full agent crew for the given goal. Returns (success, files_str)."""
    clean_output_dir()
    architect_task, developer_task, tester_task, documenter_task = create_tasks(goal)

    crew = Crew(
        agents=[architect, developer, tester, documenter],
        tasks=[architect_task, developer_task, tester_task, documenter_task],
        process=Process.sequential,
        verbose=True,
    )

    result = crew.kickoff()

    # qwen models output tool calls as JSON text instead of triggering the tools API.
    # Post-process the crew result to rescue any write_code_file calls.
    result_text = str(result) if result else ""
    post_process_tool_calls(result_text)

    # Also scan individual task outputs
    for task in [architect_task, developer_task, tester_task, documenter_task]:
        try:
            if task.output and task.output.raw:
                post_process_tool_calls(task.output.raw)
        except Exception:
            pass

    # Success = developer actually wrote .py files via the write_code_file tool
    success, files = check_output_files()
    if success:
        print(f"✅ Files written to {OUTPUT_DIR}/: {', '.join(files)}")
    else:
        print(f"⚠️  No Python files found in {OUTPUT_DIR}/")
    return success, "\n".join(files)


# ─────────────────────────────────────────────
# 🚀 CLI ENTRY POINT
# ─────────────────────────────────────────────

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="AI Software Builder Agent")
    parser.add_argument(
        "--goal",
        type=str,
        default=os.environ.get("BUILD_GOAL", "A simple Python hello world CLI script"),
        help="What to build (describe your project idea)",
    )
    args = parser.parse_args()

    print("\n🏗️  AI Software Builder Agent")
    print(f"📌 Goal: {args.goal[:80]}...")
    print(f"📁 Output: {OUTPUT_DIR}/")
    print("=" * 60)

    success, files = run_build(args.goal)

    print(f"\n{'='*60}")
    if success:
        print(f"✅ Done! Your app is in {OUTPUT_DIR}/")
        print(f"📄 Files: {files}")
    else:
        print(f"⚠️  No Python files were generated. Check the console above for errors.")