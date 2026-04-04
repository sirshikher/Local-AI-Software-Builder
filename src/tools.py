"""
tools.py — All tools agents can use to DO real things

v2 additions:
  - install_requirements: pip installs output_app/requirements.txt
    so the tester can actually run code with third-party deps.
  - run_python_file: unchanged but now preceded by install in the
    auto_fix_loop in main.py.
"""
import os
import sys
import subprocess
from crewai.tools import tool
from config import OUTPUT_DIR


@tool("Write Code File")
def write_code_file(filename: str, code: str) -> str:
    """
    Writes code to a file inside the output_app directory.
    Use this to create Python files, config files, requirements.txt, README etc.
    filename: just the filename e.g. 'main.py' or 'requirements.txt'
    code: the full content to write
    """
    try:
        # Validate Python syntax before saving .py files
        if filename.endswith(".py"):
            try:
                import ast
                ast.parse(code)
            except SyntaxError as se:
                return (
                    f"❌ SyntaxError in {filename}: {se.msg} on line {se.lineno}\n"
                    "Fix the syntax error and call Write Code File again."
                )

        filepath = os.path.join(OUTPUT_DIR, filename)
        with open(filepath, "w") as f:
            f.write(code)
        return f"✅ Written: {filepath} ({len(code)} chars)"
    except Exception as e:
        return f"❌ Error writing {filename}: {str(e)}"


write_code_file.cache_function = lambda *args, **kwargs: False


@tool("Read Code File")
def read_code_file(filename: str) -> str:
    """
    Reads a file from the output_app directory.
    Use this to review or verify code that was written.
    """
    try:
        filepath = os.path.join(OUTPUT_DIR, filename)
        with open(filepath, "r") as f:
            return f.read()
    except FileNotFoundError:
        return f"❌ File not found: {filename}"
    except Exception as e:
        return f"❌ Error reading {filename}: {str(e)}"


read_code_file.cache_function = lambda *args, **kwargs: False


@tool("Install Requirements")
def install_requirements() -> str:
    """
    Installs all packages listed in output_app/requirements.txt using pip.
    Always call this BEFORE running any Python file that uses third-party packages.
    No arguments needed.
    """
    req_path = os.path.join(OUTPUT_DIR, "requirements.txt")
    if not os.path.exists(req_path):
        return "⚠️  No requirements.txt found in output_app/ — skipping install."
    try:
        result = subprocess.run(
            [sys.executable, "-m", "pip", "install", "-r", req_path, "-q"],
            capture_output=True,
            text=True,
            timeout=60,
        )
        if result.returncode == 0:
            return f"✅ Requirements installed successfully."
        else:
            return f"❌ pip install failed:\n{result.stderr[:500]}"
    except subprocess.TimeoutExpired:
        return "⏰ pip install timed out (>60s)"
    except Exception as e:
        return f"❌ Error installing requirements: {str(e)}"


@tool("Run Python File")
def run_python_file(filename: str, args: str = "") -> str:
    """
    Executes a Python file from the output_app directory.
    Use this to test if the code runs without errors.
    filename: e.g. 'main.py'
    args: optional command line args e.g. '--help'
    NOTE: Call 'Install Requirements' first if the code has third-party imports.
    """
    try:
        filepath = os.path.join(OUTPUT_DIR, filename)
        cmd = [sys.executable, filepath] + args.split() if args.strip() else [sys.executable, filepath]
        result = subprocess.run(
            cmd, capture_output=True, text=True, timeout=10
        )
        output = result.stdout or result.stderr or "No output"
        status = "✅ Success" if result.returncode == 0 else "❌ Error"
        return f"{status}\n{output[:1500]}"
    except subprocess.TimeoutExpired:
        return "⏰ Timeout — app may be waiting for interactive input (that's OK for servers)"
    except Exception as e:
        return f"❌ Error running {filename}: {str(e)}"


@tool("List Output Files")
def list_output_files(**kwargs) -> str:
    """
    Lists all files created in the output_app directory.
    Use this to verify what has been built so far.
    """
    try:
        files = os.listdir(OUTPUT_DIR)
        if not files:
            return "No files yet."
        result = []
        for f in files:
            path = os.path.join(OUTPUT_DIR, f)
            size = os.path.getsize(path)
            result.append(f"  📄 {f} ({size} bytes)")
        return "Files in output_app/:\n" + "\n".join(result)
    except Exception as e:
        return f"❌ Error: {str(e)}"


@tool("Fix Code")
def fix_code(filename: str, issue: str, fixed_code: str) -> str:
    """
    Replaces a file with fixed code after identifying a bug.
    filename: file to fix (e.g. 'main.py')
    issue: short description of what was wrong
    fixed_code: the corrected COMPLETE file content
    """
    try:
        if filename.endswith(".py"):
            try:
                import ast
                ast.parse(fixed_code)
            except SyntaxError as se:
                return (
                    f"❌ SyntaxError in fixed code: {se.msg} on line {se.lineno}\n"
                    "The fix itself has a syntax error — try again."
                )

        filepath = os.path.join(OUTPUT_DIR, filename)
        with open(filepath, "w") as f:
            f.write(fixed_code)
        return f"✅ Fixed {filename}. Issue was: {issue}"
    except Exception as e:
        return f"❌ Error fixing {filename}: {str(e)}"


fix_code.cache_function = lambda *args, **kwargs: False
