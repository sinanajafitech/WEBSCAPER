import csv
import io
import subprocess
import sys
from pathlib import Path

from flask import Flask, render_template, request, jsonify, Response

ROOT = Path(__file__).resolve().parent.parent
SCRAPER_DIR = ROOT / "scraper"
sys.path.insert(0, str(SCRAPER_DIR))

from db import (  # noqa: E402
    init_db, list_businesses, update_business_field, delete_business,
    distinct_values, counts, FIELDS, EDITABLE_FIELDS,
)

app = Flask(__name__)
init_db()

LOG_PATH = ROOT / "data" / "scrape.log"
scrape_process: subprocess.Popen | None = None
scrape_source_label = ""


def get_filters():
    return {
        "search": request.args.get("search", "").strip(),
        "city": request.args.get("city", "").strip(),
        "source": request.args.get("source", "").strip(),
        "category": request.args.get("category", "").strip(),
    }


@app.route("/")
def index():
    return render_template(
        "index.html",
        cities=distinct_values("city"),
        sources=distinct_values("source"),
        categories=distinct_values("category"),
        counts=counts(),
    )


@app.route("/api/businesses")
def api_businesses():
    rows = list_businesses(**get_filters())
    return jsonify({"businesses": rows, "counts": counts()})


@app.route("/api/businesses/<int:business_id>", methods=["PATCH"])
def api_update_business(business_id):
    payload = request.get_json(force=True)
    field, value = payload.get("field"), payload.get("value", "")
    if field not in EDITABLE_FIELDS:
        return jsonify({"error": f"field '{field}' is not editable"}), 400
    update_business_field(business_id, field, value)
    return jsonify({"ok": True})


@app.route("/api/businesses/<int:business_id>", methods=["DELETE"])
def api_delete_business(business_id):
    delete_business(business_id)
    return jsonify({"ok": True})


@app.route("/export/csv")
def export_csv():
    rows = list_businesses(**get_filters())
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=["id"] + FIELDS + ["notes", "created_at", "updated_at"])
    writer.writeheader()
    for row in rows:
        writer.writerow(row)
    return Response(
        buf.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=businesses.csv"},
    )


@app.route("/api/refresh", methods=["POST"])
def api_refresh():
    global scrape_process, scrape_source_label
    if scrape_process is not None and scrape_process.poll() is None:
        return jsonify({"error": "A scrape is already running"}), 409

    payload = request.get_json(force=True) or {}
    source = payload.get("source", "all")
    limit = payload.get("limit")

    cmd = [sys.executable, "run_all.py", "--source", source]
    if limit:
        cmd += ["--limit", str(int(limit))]

    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    log_file = open(LOG_PATH, "w")
    scrape_process = subprocess.Popen(
        cmd, cwd=SCRAPER_DIR, stdout=log_file, stderr=subprocess.STDOUT,
    )
    scrape_source_label = source
    return jsonify({"ok": True, "source": source})


@app.route("/api/refresh/status")
def api_refresh_status():
    running = scrape_process is not None and scrape_process.poll() is None
    tail = ""
    if LOG_PATH.exists():
        lines = LOG_PATH.read_text(errors="ignore").splitlines()
        tail = "\n".join(lines[-15:])
    return jsonify({"running": running, "source": scrape_source_label, "log_tail": tail, "counts": counts()})


if __name__ == "__main__":
    app.run(debug=True, port=5050)
