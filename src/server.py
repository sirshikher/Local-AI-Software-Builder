"""
server.py — Flask web server for the AI Software Builder Agent
Run: python src/server.py
Opens: http://localhost:8080
"""
import os
import re
import sys
import json
import queue
import threading
from flask import Flask, request, Response, send_from_directory

# ── Ensure src/ is on the path so local imports work ──
SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from main import run_build
from config import OUTPUT_DIR

# Strip ANSI terminal colour/formatting codes
_ANSI_RE = re.compile(r"\x1b\[[0-9;]*[mGKHF]|\x1b\].*?(?:\x07|\x1b\\)")

def strip_ansi(text: str) -> str:
    return _ANSI_RE.sub("", text)

app = Flask(__name__, static_folder=os.path.join(SRC_DIR, "ui"))

# ─────────────────────────────────────────────
# Routes
# ─────────────────────────────────────────────

@app.route("/")
def index():
    return send_from_directory(app.static_folder, "index.html")


@app.route("/build", methods=["POST"])
def build():
    """
    Accept a JSON body {"goal": "..."} and stream agent output via SSE.
    Each line of stdout/stderr gets emitted as:
        data: <line>\n\n
    A final event signals completion:
        data: __DONE__\n\n  or  data: __ERROR__\n\n
    """
    body = request.get_json(silent=True) or {}
    goal = (body.get("goal") or "").strip()

    if not goal:
        return {"error": "No goal provided"}, 400

    log_queue: queue.Queue = queue.Queue()

    def run():
        """Run the crew in a thread, pushing captured stdout to the queue."""
        import io
        from contextlib import redirect_stdout, redirect_stderr

        class QueueWriter(io.TextIOBase):
            def write(self, s):
                clean = strip_ansi(s)
                if clean and clean.strip():
                    log_queue.put(clean.rstrip())
                return len(s)
            def flush(self):
                pass

        writer = QueueWriter()
        try:
            with redirect_stdout(writer), redirect_stderr(writer):
                success, _ = run_build(goal)
            log_queue.put("__DONE__" if success else "__ERROR__")
        except Exception as e:
            log_queue.put(f"❌ Fatal error: {e}")
            log_queue.put("__ERROR__")

    thread = threading.Thread(target=run, daemon=True)
    thread.start()

    def event_stream():
        while True:
            try:
                line = log_queue.get(timeout=300)  # 5 min max
                yield f"data: {line}\n\n"
                if line in ("__DONE__", "__ERROR__"):
                    break
            except queue.Empty:
                yield "data: __ERROR__\n\n"
                break

    return Response(event_stream(), mimetype="text/event-stream",
                    headers={"Cache-Control": "no-cache",
                             "X-Accel-Buffering": "no"})


@app.route("/files", methods=["GET"])
def list_files():
    """Return list of files generated in output_app/."""
    try:
        files = []
        for f in os.listdir(OUTPUT_DIR):
            path = os.path.join(OUTPUT_DIR, f)
            files.append({"name": f, "size": os.path.getsize(path)})
        return {"files": files}
    except Exception as e:
        return {"error": str(e)}, 500


if __name__ == "__main__":
    print("\n🌐 AI Builder Web UI")
    print("   Open: http://localhost:8080")
    print("=" * 40)
    app.run(host="0.0.0.0", port=8080, debug=False, threaded=True)