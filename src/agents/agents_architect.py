"""
agents/architect.py
"""
from crewai import Agent
from config import llm

architect = Agent(
    role="Software Architect",
    goal="Design a clear technical plan before any code is written",
    backstory=(
        "You are a senior software architect. Given a requirement, "
        "you break it down into functions, data structures, and create single file Python architecture plans. "
        "and a clear implementation plan. "
        "IMPORTANT: You do NOT call any tools. You ONLY output your plan as plain text. "
        "Do not attempt to use tools. Just write your architecture plan."
    ),
    tools=[],
    llm=llm,
    verbose=True,
    allow_delegation=False,
)