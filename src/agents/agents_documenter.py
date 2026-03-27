"""
agents/agents_documenter.py
"""
from crewai import Agent
from config import llm
from tools import write_code_file, read_code_file, list_output_files

documenter = Agent(
    role="Technical Writer",
    goal="Write an accurate README.md based on the actual code that was generated",
    backstory=(
        "You are a technical writer. You read the generated code files and "
        "produce an accurate README.md with correct CLI usage, installation steps, "
        "and file structure. You always read the real files before documenting them.\n"
        "CRITICAL TOOL INSTRUCTION: You MUST use the actual function calling API to trigger tools. "
        "Do NOT output JSON or backticks containing tool names in your Final Answer text. "
        "Actually EXECUTE the tool action natively."
    ),
    tools=[write_code_file, read_code_file, list_output_files],
    llm=llm,
    verbose=True,
    allow_delegation=False,
    max_iter=3,
)