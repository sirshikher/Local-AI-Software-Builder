"""
config.py — Central configuration for the AI Software Builder Agent

Uses CrewAI's native OpenAI provider pointed at a local Ollama instance,
so NO external API calls are ever made. LiteLLM is NOT required.

Setup:
    1. Run Ollama:        ollama serve
    2. Pull a model:      ollama pull qwen2.5-coder:3b
    3. Copy .env.example to .env and set OLLAMA_MODEL if desired.
    4. Start the server:  python src/server.py
"""
import os
from crewai import LLM

# CrewAI requires OPENAI_API_KEY to be set even when using a local Ollama endpoint.
# The actual value is never sent to OpenAI — it only satisfies the library's validation.
os.environ.setdefault("OPENAI_API_KEY", "NA")

# ── Ollama configuration ─────────────────────────────────────────────────────
# Override via environment variables in your .env file.
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434/v1")
OLLAMA_MODEL    = os.getenv("OLLAMA_MODEL", "qwen2.5-coder:3b")

llm = LLM(
    model=OLLAMA_MODEL,
    base_url=OLLAMA_BASE_URL,
    api_key="NA",            # Ignored by Ollama; required by CrewAI client
)

# ── Output directory (agent writes generated files here) ─────────────────────
OUTPUT_DIR = os.path.join(os.path.dirname(__file__), "output_app")
os.makedirs(OUTPUT_DIR, exist_ok=True)

# ── Feature flags ────────────────────────────────────────────────────────────
# SINGLE_FILE_MODE: when True, forces ALL generated code into a single main.py.
# Recommended for small models (<=7B params) that struggle with multi-file projects.
# Set to "false" in .env when using a more capable model (e.g. deepseek-coder:33b).
SINGLE_FILE_MODE: bool = os.getenv("SINGLE_FILE_MODE", "true").lower() == "true"