# 🤖 Local AI Software Builder Agent

A fully **local, privacy-first** AI agent that builds complete Python projects from a plain-English description. Built with [CrewAI](https://github.com/joaomdmoura/crewAI) and [Ollama](https://ollama.ai) — **no OpenAI or cloud API required**.

> **Security note**: All inference runs on your machine via Ollama. No data leaves your system.

---

## ✨ Features

- 🧠 **4-agent pipeline**: Architect → Developer → QA Engineer → Technical Writer
- 📁 **Strict single-file output**: All generated code goes into `main.py`
- 🌐 **Web UI**: Real-time streaming logs via Server-Sent Events (SSE)
- 🔧 **Post-processing rescue**: Intercepts tool calls emitted as text by small models
- ✅ **Syntax validation**: Rejects invalid Python before writing files
- 🔒 **100% local**: Uses `qwen2.5-coder:3b` (or any Ollama model) — no LiteLLM

---
<img width="477" height="725" alt="Screenshot 2026-03-28 at 12 18 14 AM" src="https://github.com/user-attachments/assets/d2b2b91c-a5a0-4bfe-86d6-318a01a7f709" />

---

## 📋 Prerequisites

- Python 3.11+
- [Ollama](https://ollama.ai) installed and running
- A compatible code model pulled (recommended: `qwen2.5-coder:3b`)

---

## 🚀 Quick Start

### 1. Install Ollama & pull a model

```bash
# Install Ollama from https://ollama.ai, then:
ollama pull qwen2.5-coder:3b
ollama serve
```

### 2. Clone & set up the project

```bash
git clone <repository-url>
cd task-automation-agent

# Create and activate virtual environment
python3 -m venv venv
source venv/bin/activate      # macOS/Linux
# venv\Scripts\activate       # Windows

# Install dependencies
pip install -r requirements.txt
```

### 3. Configure environment

```bash
cp .env.example .env
# Edit .env if you want to change the model or Ollama URL
```

### 4. Start the server

```bash
python src/server.py
```

Open **http://localhost:8080** in your browser.

---

## 🗂 Project Structure

```
task-automation-agent/
├── src/
│   ├── main.py          # Crew orchestration + post-processing rescue logic
│   ├── server.py        # Flask web server with SSE streaming
│   ├── config.py        # Ollama/LLM configuration (reads from .env)
│   ├── tasks.py         # Agent task definitions
│   ├── tools.py         # File I/O tools (write, read, run Python)
│   ├── agents/
│   │   ├── agents_architect.py
│   │   ├── agents_developer.py
│   │   ├── agents_tester.py
│   │   └── agents_documenter.py
│   ├── output_app/      # Generated project files (git-ignored)
│   └── ui/
│       └── index.html   # Web UI
├── .env.example         # Environment variable template
├── .gitignore
├── requirements.txt
└── README.md
```

---

## ⚙️  Configuration

| Variable | Default | Description |
|---|---|---|
| `OLLAMA_BASE_URL` | `http://localhost:11434/v1` | Ollama server URL |
| `OLLAMA_MODEL` | `qwen2.5-coder:3b` | Model to use for code generation |
| `OPENAI_API_KEY` | `NA` | Required by CrewAI — never sent to OpenAI |

---

## 🔒 Security

- **No cloud calls**: All LLM inference happens locally via Ollama.
- **`OPENAI_API_KEY=NA`**: CrewAI's library internally validates this env var exists but it is **never transmitted** when `base_url` points to `localhost`.
- **Never commit `.env`**: The `.gitignore` excludes it; use `.env.example` as a template.

---

## 🤝 Contributing

Pull requests are welcome! For major changes, please open an issue first.

## 📄 License

MIT License
