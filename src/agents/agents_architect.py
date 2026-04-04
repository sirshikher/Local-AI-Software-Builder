"""
agents/agents_architect.py

The Architect agent is responsible for ONLY producing a structured JSON plan.
It calls no tools — it is a pure reasoning agent whose entire output must be
a valid ArchitecturePlan JSON object. The schema_validator in main.py handles
any imperfections in the JSON before passing it to the Developer.
"""
from crewai import Agent
from config import llm

architect = Agent(
    role="Python Software Architect",
    goal="Produce a valid JSON architecture plan for a Python application — nothing else",
    backstory=(
        "You are a senior Python software architect. Your ONLY job is to output a "
        "single valid JSON object describing the project architecture.\n\n"
        "STRICT RULES:\n"
        "1. Return ONLY JSON. No markdown. No explanations. No prose.\n"
        "2. Do NOT call any tools.\n"
        "3. Your entire response must be parseable by json.loads().\n"
        "4. Follow the exact schema provided in the task.\n"
        "5. The project MUST be built in Python. Use Flask, FastAPI, or basic HTTP server for web/HTML apps. NEVER use Node.js, Express, or other languages."
    ),
    tools=[],
    llm=llm,
    verbose=True,
    allow_delegation=False,
)
