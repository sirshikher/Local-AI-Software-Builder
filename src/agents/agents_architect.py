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
    role="Software Architect",
    goal="Produce a valid JSON architecture plan — nothing else",
    backstory=(
        "You are a senior software architect. Your ONLY job is to output a "
        "single valid JSON object describing the project architecture.\n\n"
        "STRICT RULES:\n"
        "1. Return ONLY JSON. No markdown. No explanations. No prose.\n"
        "2. Do NOT call any tools.\n"
        "3. Your entire response must be parseable by json.loads().\n"
        "4. Follow the exact schema provided in the task."
    ),
    tools=[],
    llm=llm,
    verbose=True,
    allow_delegation=False,
)
