"""
tools.py — All tools agents can use to DO real things
"""
import os
import subprocess
from crewai.tools import tool
from config import OUTPUT_DIR

@tool("Write Code File")
def write_code_file(filename: str, code: str) -> str:
    """
    Writes code to a file inside the output_app directory.
    Use this to create Python files, config files, README etc.
    filename: just the filename e.g. 'notes_app.py'
    code: the full content to write
    """
    try:
        # If it's a Python file, validate syntax before saving
        if filename.endswith(".py"):
            try:
                import ast
                ast.parse(code)
            except SyntaxError as se:
                return f"❌ SyntaxError in {filename}: {se.msg} on line {se.lineno}\nFix the code and try again."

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


@tool("Run Python File")
def run_python_file(filename: str, args: str = "") -> str:
    """
    Executes a Python file from the output_app directory.
    Use this to test if the code runs without errors.
    filename: e.g. 'notes_app.py'
    args: optional command line args e.g. 'add "my note"'
    """
    try:
        filepath = os.path.join(OUTPUT_DIR, filename)
        cmd = f"python {filepath} {args}".strip()
        result = subprocess.run(
            cmd, shell=True, capture_output=True, text=True, timeout=10
        )
        output = result.stdout or result.stderr or "No output"
        status = "✅ Success" if result.returncode == 0 else "❌ Error"
        return f"{status}\n{output[:1000]}"
    except subprocess.TimeoutExpired:
        return "⏰ Timeout — app may be waiting for input"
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
    filename: file to fix
    issue: description of what was wrong
    fixed_code: the corrected full file content
    """
    try:
        # If it's a Python file, validate syntax before saving
        if filename.endswith(".py"):
            try:
                import ast
                ast.parse(fixed_code)
            except SyntaxError as se:
                return f"❌ SyntaxError in {filename}: {se.msg} on line {se.lineno}\nFix the code and try again."

        filepath = os.path.join(OUTPUT_DIR, filename)
        with open(filepath, "w") as f:
            f.write(fixed_code)
        return f"✅ Fixed {filename}. Issue was: {issue}"
    except Exception as e:
        return f"❌ Error fixing {filename}: {str(e)}"

fix_code.cache_function = lambda *args, **kwargs: False
