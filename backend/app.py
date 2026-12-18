"""DeployMate AI backend: serves the website and the diagnosis + history API.

Run:  python app.py   then open http://localhost:5000
"""
import json
import os
import sqlite3
import time
from contextlib import closing
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask, g, jsonify, request, send_from_directory

load_dotenv(Path(__file__).parent / ".env")

import diagnosis  # noqa: E402  (reads DEPLOYMATE_MODEL from .env)

FRONTEND = Path(__file__).resolve().parent.parent / "frontend"
DB_PATH = Path(os.environ.get("DEPLOYMATE_DB", Path(__file__).parent / "deploymate.db"))
MAX_TEXT = 20_000
MAX_IMAGE = 5 * 1024 * 1024
HISTORY_LIMIT = 300

app = Flask(__name__, static_folder=None)
app.config["MAX_CONTENT_LENGTH"] = MAX_IMAGE + 1024 * 1024


# ---- database ----
def db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(_exc):
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


def init_db():
    with closing(sqlite3.connect(DB_PATH)) as conn:
        conn.execute("""CREATE TABLE IF NOT EXISTS history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at REAL NOT NULL,
            error_type TEXT,
            input TEXT,
            has_image INTEGER NOT NULL DEFAULT 0,
            result TEXT NOT NULL)""")
        conn.commit()


def row_to_entry(r):
    return {**json.loads(r["result"]), "id": r["id"], "at": int(r["created_at"] * 1000),
            "input": r["input"], "img": bool(r["has_image"])}


# ---- pages ----
@app.get("/")
def index():
    return send_from_directory(FRONTEND, "index.html")


@app.get("/img/<path:name>")
def image(name):
    return send_from_directory(FRONTEND / "img", name)


# ---- API ----
@app.get("/api/health")
def health():
    return jsonify(ok=True, ai=diagnosis.ai_ready(), model=diagnosis.MODEL, known_errors=len(diagnosis.ERRORS))


@app.post("/api/diagnose")
def diagnose():
    error_type = (request.form.get("type") or "").strip()
    text = (request.form.get("text") or "").strip()
    file = request.files.get("image")

    if error_type and error_type not in diagnosis.TYPES:
        return jsonify(error="Unknown error type."), 400
    if len(text) > MAX_TEXT:
        return jsonify(error=f"The log is too long. Paste the part around the error (under {MAX_TEXT:,} characters)."), 400

    image, image_type = None, ""
    if file and file.filename:
        image_type = file.mimetype
        if image_type not in diagnosis.IMAGE_TYPES:
            return jsonify(error="Use a PNG, JPG, WebP or GIF screenshot."), 400
        image = file.read()
        if len(image) > MAX_IMAGE:
            return jsonify(error="That image is over 5 MB. Crop it to the error and try again."), 400

    if not (text or image or error_type):
        return jsonify(error="Choose a system, paste the error, or upload a screenshot first."), 400

    result, note = diagnosis.diagnose(error_type, text, image, image_type)
    if result is None:
        return jsonify(error=note or "No known error matched. Choose a system to get a checklist, or add more of the log."), 422

    conn = db()
    cur = conn.execute("INSERT INTO history (created_at, error_type, input, has_image, result) VALUES (?,?,?,?,?)",
                       (time.time(), error_type, text[:400], int(bool(image)), json.dumps(result)))
    # keep only the newest entries
    conn.execute("DELETE FROM history WHERE id NOT IN (SELECT id FROM history ORDER BY id DESC LIMIT ?)", (HISTORY_LIMIT,))
    conn.commit()
    entry = row_to_entry(conn.execute("SELECT * FROM history WHERE id=?", (cur.lastrowid,)).fetchone())
    return jsonify(result=entry, note=note)


@app.get("/api/history")
def history():
    rows = db().execute("SELECT * FROM history ORDER BY id DESC LIMIT ?", (HISTORY_LIMIT,)).fetchall()
    return jsonify(items=[row_to_entry(r) for r in rows])


@app.delete("/api/history/<int:entry_id>")
def delete_entry(entry_id):
    conn = db()
    conn.execute("DELETE FROM history WHERE id=?", (entry_id,))
    conn.commit()
    return jsonify(ok=True)


@app.delete("/api/history")
def clear_history():
    conn = db()
    conn.execute("DELETE FROM history")
    conn.commit()
    return jsonify(ok=True)


@app.errorhandler(413)
def too_large(_e):
    return jsonify(error="That upload is too large. Keep screenshots under 5 MB."), 413


init_db()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    print(f"DeployMate AI running at http://localhost:{port}  (AI {'on' if diagnosis.ai_ready() else 'off'})")
    app.run(host="127.0.0.1", port=port, debug=os.environ.get("FLASK_DEBUG") == "1")
