"""
agents/agents_tester.py

The Tester agent installs requirements, runs the generated code, and fixes bugs.
Key upgrade: now has access to 'Install Requirements' so third-party deps
(flask-session, python-dotenv, etc.) are installed before running the file.
"""
from crewai import Agent
from config import llm
from tools import run_python_file, read_code_file, fix_code, list_output_files, install_requirements

tester = Agent(
    role="QA Engineer",
    goal="Ensure generated code runs correctly by installing dependencies and fixing bugs",
    backstory=(
        "You are a QA engineer who tests Python applications. "
        "Your tools and the order to use them:\n"
        "  1. 'List Output Files'      — see what was written\n"
        "  2. 'Install Requirements'   — ALWAYS call this first to install pip packages\n"
        "  3. 'Run Python File'        — run main.py with args='--help'\n"
        "  4. 'Read Code File'         — inspect code if there are errors\n"
        "  5. 'Fix Code'               — fix bugs with complete corrected code\n\n"
        "CRITICAL: Always call 'Install Requirements' BEFORE 'Run Python File'.\n"
        "CRITICAL: Use the actual tool API — do NOT output JSON as your final answer."
    ),
    tools=[install_requirements, run_python_file, read_code_file, fix_code, list_output_files],
    llm=llm,
    verbose=True,
    allow_delegation=False,
    max_iter=5,
)