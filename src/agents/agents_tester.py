"""
agents/agents_tester.py
"""
from crewai import Agent
from config import llm
from tools import run_python_file, read_code_file, fix_code, list_output_files

tester = Agent(
    role="QA Engineer",
    goal="Test generated Python applications and fix bugs using the available tools",
    backstory=(
        "You are a QA engineer who tests Python applications. "
        "You run files using 'Run Python File', read them with 'Read Code File', "
        "and fix bugs with 'Fix Code'. You verify the app works correctly.\n"
        "CRITICAL TOOL INSTRUCTION: You MUST use the actual function calling API to trigger tools. "
        "Do NOT output JSON or backticks containing tool names in your Final Answer text. "
        "Actually EXECUTE the tool action natively."
    ),
    tools=[run_python_file, read_code_file, fix_code, list_output_files],
    llm=llm,
    verbose=True,
    allow_delegation=False,
    max_iter=3,
)