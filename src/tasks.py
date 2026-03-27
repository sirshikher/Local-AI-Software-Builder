"""
tasks.py — Task factory for the builder pipeline.
Call create_tasks(build_goal) to get fresh Task objects with the given goal.
"""
from crewai import Task
from agents.agents_architect import architect
from agents.agents_developer import developer
from agents.agents_tester import tester
from agents.agents_documenter import documenter


def create_tasks(build_goal: str):
    """Create and return all four tasks with the given build_goal injected."""

    architect_task = Task(
        description=f"""
        Design the technical architecture for this project:

        PROJECT: {build_goal}

        IMPORTANT: Do NOT call any tools. Do NOT use any functions.
        Just write your architecture plan as plain text and return it.

        Your output MUST start with a clearly formatted file list like this:
        FILES:
        - main.py
        - requirements.txt

        CRITICAL RULES:
        1. ALL Python code must go into ONE single file (e.g., main.py). 
        2. DO NOT split code into utils.py, models.py, config.py, etc. Small models fail at multi-file projects.
        3. Never list a file you are not 100% sure will be fully implemented.

        Then continue with:
        1. Key functions needed (all inside main.py)
        2. Data structures / schemas required
        3. CLI commands and how they'll work (e.g. python main.py --url <URL>)
        4. Edge cases to handle
        """,
        expected_output="A detailed technical architecture plan starting with a FILES: section. Only 1 Python file is allowed.",
        agent=architect,
    )

    developer_task = Task(
        description=f"""
        Using the architecture plan above, write ALL the code files for this project.

        PROJECT: {build_goal}

        STRICT RULES:
        1. Read the FILES: list from the architect's plan. Those are the EXACT filenames to use.
        2. For EVERY file listed, call the 'Write Code File' tool:
           - filename: the exact filename (e.g. 'main.py')
           - code: the COMPLETE file content — no truncation, no placeholders, no TODOs
        3. IMPORTANT: ALL code must go into main.py. DO NOT use import statements for local files (e.g. no `from utils import foo`).
        4. Write each file fully and completely before moving to the next.
        5. Only use tools: 'Write Code File', 'Read Code File', 'List Output Files'.
        6. Do NOT invent tool names. Functions belong INSIDE the code you write, not as tools to call.
        7. After writing all files, call 'List Output Files' to confirm they are all present.
        """,
        expected_output="All code files from the architect's file list written to output_app/ using Write Code File.",
        agent=developer,
        context=[architect_task],
    )

    tester_task = Task(
        description="""
        Test the application to ensure it runs without syntax or import errors.

        Steps:
        1. Call 'List Output Files' to see the main entry point (usually main.py).
        2. Call 'Run Python File' with filename='main.py' and args='--help'.
        3. If it crashes with an import error or traceback, call 'Read Code File' to find the issue, then 'Fix Code' to repair it.
        4. Re-run with '--help' until it prints the usage instructions successfully.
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
        2. Call 'Read Code File' on the main .py file to see its argparse or click commands.
        3. Write README.md (call 'Write Code File' with filename='README.md') including:
           - Project title and description
           - Installation: pip install commands based on imports you saw in the code
           - Usage: exact CLI examples based on reading the main.py code
        """,
        expected_output="README.md saved to output_app/ accurately reflecting the actual built project.",
        agent=documenter,
        context=[developer_task, tester_task],
    )

    return architect_task, developer_task, tester_task, documenter_task
