"""Nexora Studio — Flask API on Render, called cross-origin by the Vercel frontend."""
import os
import secrets
from functools import wraps
from pathlib import Path

import psycopg2
import psycopg2.extras
from flask import Flask, request, jsonify, send_from_directory, g, make_response
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token

from core.orchestrator import ProductionCore

# --------------------------------------------------------------------------- config
APP_DIR = Path(__file__).parent.resolve()

DATABASE_URL      = os.environ["DATABASE_URL"]
GOOGLE_CLIENT_ID  = os.environ.get(
    "GOOGLE_CLIENT_ID",
    "243689444748-tm3cu1e9jg9j3tf8i2h2f0cgnpgsr239.apps.googleusercontent.com",
)
ADMIN_EMAILS = {
    e.strip().lower()
    for e in os.environ.get("ADMIN_EMAILS", "").split(",")
    if e.strip()
}
STUDIO_OUTPUT_DIR = os.environ.get("STUDIO_OUTPUT_DIR", "uploads/videos")

# NEW: list of allowed frontend origins (comma-separated). "*" is NOT allowed
# because we use credentialed cookies.
CORS_ORIGINS = {
    o.strip().rstrip("/")
    for o in os.environ.get("CORS_ORIGIN", "").split(",")
    if o.strip()
}

# NEW: cross-site cookies need SameSite=None + Secure. Both must be true here.
COOKIE_SECURE   = os.environ.get("COOKIE_SECURE", "true").lower() == "true"
COOKIE_SAMESITE = os.environ.get("COOKIE_SAMESITE", "None")
SESSION_COOKIE  = "studio_session"
SESSION_DAYS    = 7

app = Flask(__name__, static_folder=None)


# --------------------------------------------------------------------------- CORS  (NEW)
@app.before_request
def _cors_preflight():
    if request.method == "OPTIONS":
        return make_response("", 204)


@app.after_request
def _cors_headers(response):
    origin = request.headers.get("Origin", "").rstrip("/")
    if origin and origin in CORS_ORIGINS:
        response.headers["Access-Control-Allow-Origin"]      = origin
        response.headers["Access-Control-Allow-Credentials"] = "true"
        response.headers["Access-Control-Allow-Headers"]     = "Content-Type, Authorization"
        response.headers["Access-Control-Allow-Methods"]     = "GET,POST,DELETE,OPTIONS"
        response.headers["Vary"]                             = "Origin"
    return response


# --------------------------------------------------------------------------- db
def get_db():
    if "db" not in g:
        g.db = psycopg2.connect(DATABASE_URL)
    return g.db


@app.teardown_appcontext
def _close_db(_exc):
    db = g.pop("db", None)
    if db is not None:
        db.close()


# --------------------------------------------------------------------------- auth
def current_admin():
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        return None
    db = get_db()
    with db.cursor() as cur:
        cur.execute(
            "SELECT email FROM sessions WHERE token=%s AND expires_at > NOW()",
            (token,),
        )
        row = cur.fetchone()
        return row[0] if row else None


def require_admin(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        email = current_admin()
        if not email:
            return jsonify({"error": "Unauthorized"}), 401
        g.admin_email = email
        return fn(*args, **kwargs)
    return wrapper


@app.post("/api/auth/google")
def auth_google():
    payload    = request.get_json(silent=True) or {}
    credential = payload.get("credential")
    if not credential:
        return jsonify({"error": "Missing credential"}), 400

    try:
        info = id_token.verify_oauth2_token(
            credential, google_requests.Request(), GOOGLE_CLIENT_ID
        )
    except Exception as exc:
        return jsonify({"error": f"Invalid token: {exc}"}), 401

    email = (info.get("email") or "").lower()
    if not email:
        return jsonify({"error": "Token had no email"}), 401
    if ADMIN_EMAILS and email not in ADMIN_EMAILS:
        return jsonify({"error": "Not an admin"}), 403

    token = secrets.token_urlsafe(32)
    db = get_db()
    with db.cursor() as cur:
        cur.execute(
            "INSERT INTO sessions (token, email, expires_at) "
            "VALUES (%s, %s, NOW() + INTERVAL '%s days')",
            (token, email, SESSION_DAYS),
        )
    db.commit()

    resp = jsonify({"ok": True, "email": email})
    resp.set_cookie(
        SESSION_COOKIE, token,
        httponly=True, secure=COOKIE_SECURE,
        samesite=COOKIE_SAMESITE,
        max_age=SESSION_DAYS * 24 * 3600,
    )
    return resp


@app.get("/api/auth/me")
def auth_me():
    email = current_admin()
    if not email:
        return jsonify({"error": "Unauthorized"}), 401
    return jsonify({"email": email})


@app.post("/api/auth/logout")
def auth_logout():
    token = request.cookies.get(SESSION_COOKIE)
    if token:
        db = get_db()
        with db.cursor() as cur:
            cur.execute("DELETE FROM sessions WHERE token=%s", (token,))
        db.commit()
    resp = jsonify({"ok": True})
    resp.delete_cookie(SESSION_COOKIE)
    return resp


# --------------------------------------------------------------------------- dashboard
@app.get("/api/studio/dashboard")
@require_admin
def dashboard():
    db = get_db()
    with db.cursor() as cur:
        cur.execute("SELECT status, COUNT(*) FROM studio_projects GROUP BY status")
        counts = dict(cur.fetchall())
    return jsonify({"productions": {
        "queued":    counts.get("queued", 0),
        "rendering": counts.get("rendering", 0),
        "ready":     counts.get("ready", 0),
        "failed":    counts.get("failed", 0),
        "approved":  counts.get("approved", 0),
    }})


@app.get("/api/studio/productions")
@require_admin
def productions_list():
    db = get_db()
    with db.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
        cur.execute(
            "SELECT id, title, status, video_path, created_at "
            "FROM studio_projects ORDER BY created_at DESC LIMIT 200"
        )
        rows = cur.fetchall()
    return jsonify({"items": [{
        "id":         str(r["id"]),
        "title":      r["title"],
        "status":     r["status"],
        "video_url":  f"/uploads/videos/{r['id']}/final_video.mp4"
                      if r["video_path"] else None,
        "created_at": r["created_at"].isoformat() if r["created_at"] else None,
    } for r in rows]})


@app.get("/api/studio/production/<project_id>")
@require_admin
def production_detail(project_id):
    db = get_db()
    with db.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
        cur.execute(
            "SELECT id, title, status, video_path, notes "
            "FROM studio_projects WHERE id=%s", (project_id,),
        )
        row = cur.fetchone()
    if not row:
        return jsonify({"error": "Not found"}), 404
    return jsonify({"production": {
        "id":        str(row["id"]),
        "title":     row["title"],
        "status":    row["status"],
        "video_url": f"/uploads/videos/{row['id']}/final_video.mp4"
                     if row["video_path"] else None,
        "notes":     row["notes"] or "",
    }})


@app.post("/api/studio/generate/<lesson_id>")
@require_admin
def generate(lesson_id):
    payload   = request.get_json(silent=True) or {}
    raw_voice = str(payload.get("voice", "en")).lower()
    language  = "sw" if raw_voice.startswith("sw") else "en"

    db = get_db()
    with db.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
        cur.execute("SELECT id, title, notes FROM courses WHERE id=%s", (lesson_id,))
        course = cur.fetchone()
    if not course:
        return jsonify({"error": "Lesson not found"}), 404
    if not course["notes"]:
        return jsonify({"error": "Lesson has no notes"}), 400

    try:
        core = ProductionCore(db, output_root=STUDIO_OUTPUT_DIR)
        project_id = core.receive_lesson(
            lesson_id=course["id"], title=course["title"],
            notes=course["notes"], language=language,
        )
    except Exception as exc:
        app.logger.exception("Generation failed")
        return jsonify({"error": str(exc)}), 500

    with db.cursor() as cur:
        cur.execute(
            "UPDATE studio_projects SET notes=%s, language=%s WHERE id=%s",
            (course["notes"], language, project_id),
        )
    db.commit()
    return jsonify({"project_id": project_id, "status": "ready"})


@app.post("/api/studio/approve/<project_id>")
@require_admin
def approve(project_id):
    db = get_db()
    with db.cursor() as cur:
        cur.execute(
            "UPDATE studio_projects SET status='approved' "
            "WHERE id=%s AND status='ready'", (project_id,),
        )
        if cur.rowcount == 0:
            return jsonify({"error": "Not ready for approval"}), 400
    db.commit()
    return jsonify({"ok": True})


@app.delete("/api/studio/production/<project_id>")
@require_admin
def delete_production(project_id):
    db = get_db()
    with db.cursor() as cur:
        cur.execute("DELETE FROM studio_projects WHERE id=%s", (project_id,))
        if cur.rowcount == 0:
            return jsonify({"error": "Not found"}), 404
    db.commit()
    return jsonify({"ok": True})


@app.get("/api/courses")
@require_admin
def courses_list():
    db = get_db()
    with db.cursor() as cur:
        cur.execute("SELECT id, title FROM courses ORDER BY created_at DESC")
        rows = cur.fetchall()
    return jsonify({"courses": [{"id": str(r[0]), "title": r[1]} for r in rows]})


@app.get("/uploads/videos/<path:subpath>")
def serve_media(subpath):
    root   = Path(STUDIO_OUTPUT_DIR).resolve()
    target = (root / subpath).resolve()
    if root != target and root not in target.parents:
        return jsonify({"error": "Forbidden"}), 403
    if not target.exists():
        return jsonify({"error": "Not found"}), 404
    return send_from_directory(root, subpath)


@app.get("/api/health")
def health():
    return jsonify({"ok": True})


@app.get("/")
def index():
    # Not used by Vercel, but handy as a smoke test: opening the Render URL
    # should return JSON, not 404.
    return jsonify({"service": "nexora-studio-api", "status": "ok"})


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=True)
