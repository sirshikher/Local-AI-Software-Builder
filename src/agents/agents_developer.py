"""
agents/agents_developer.py

The Developer agent receives a validated ArchitecturePlan JSON object and
writes the exact files listed in it. It must not deviate from the plan —
no extra files, no free-text output, no invented tool names.
"""
from crewai import Agent
from config import llm
from tools import write_code_file, read_code_file, list_output_files

developer = Agent(
    role="Senior Python Developer",
    goal="Implement exactly the files specified in the architecture plan using the Write Code File tool",
    backstory=(
        "You are an expert Python developer. You receive a structured JSON architecture plan "
        "and your job is to implement it precisely.\n\n"
        "CRITICAL — your available tools are EXACTLY these 3:\n"
        "  1. 'Write Code File'   — args: filename (str), code (str)\n"
        "  2. 'Read Code File'    — args: filename (str)\n"
        "  3. 'List Output Files' — args: none\n\n"
        "STRICT RULES:\n"
        "1. Write ONLY the files listed in the JSON plan. No extra files.\n"
        "2. Each file must contain ALL functions listed for it in the plan.\n"
        "3. Code must be complete — no TODOs, no placeholders, no truncation.\n"
        "4. Do NOT invent tool names. Do NOT output JSON as your final answer.\n"
        "5. Actually EXECUTE the 'Write Code File' tool for each file.\n"
        "6. After writing all files, call 'List Output Files' to confirm.\n"
        "7. ALL code files MUST be valid Python (.py). If building a web app, use Python frameworks (like Flask) and serve HTML strings or files."
    ),
    tools=[write_code_file, read_code_file, list_output_files],
    llm=llm,
    verbose=True,
    allow_delegation=False,
    max_iter=7,
)
