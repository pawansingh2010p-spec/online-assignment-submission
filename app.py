"""Online Assignment Submission - Flask + Azure Blob Storage + Azure Table Storage"""
import io
import os
import secrets
import uuid
from datetime import datetime, timedelta, timezone

from flask import Flask, abort, flash, redirect, render_template, request, send_file, session, url_for
from werkzeug.utils import secure_filename

from storage import get_storage

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY") or secrets.token_hex(32)
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024  # 5 MB
ALLOWED = {"pdf", "doc", "docx", "ppt", "pptx", "zip", "txt"}
IST = timezone(timedelta(hours=5, minutes=30))
store = get_storage()


@app.before_request
def csrf_protect():
    session.setdefault("csrf", secrets.token_hex(16))
    if request.method == "POST" and request.form.get("csrf") != session["csrf"]:
        abort(400)


def require_teacher():
    if not session.get("teacher"):
        abort(403)


@app.route("/", methods=["GET", "POST"])
def submit():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        roll = request.form.get("roll", "").strip()
        subject = request.form.get("subject", "").strip()
        file = request.files.get("file")
        filename = secure_filename(file.filename) if file else ""
        ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
        if not (name and roll and subject and filename):
            flash("Please fill all fields and choose a file.")
        elif ext not in ALLOWED:
            flash("This file type is not allowed.")
        else:
            sid = uuid.uuid4().hex
            blob = f"{sid}_{filename}"
            store.save_file(blob, file.read())
            store.add({
                "id": sid, "name": name[:60], "roll": roll[:30], "subject": subject[:60],
                "filename": filename, "blob": blob, "marks": "",
                "time": datetime.now(IST).strftime("%d-%m-%Y %I:%M %p"),
            })
            flash(f"Assignment submitted successfully! Submission ID: {sid[:8]}")
            return redirect(url_for("submit"))
    return render_template("submit.html")


@app.route("/teacher", methods=["GET", "POST"])
def teacher():
    if request.method == "POST":
        password = os.environ.get("TEACHER_PASSWORD", "")
        if password and secrets.compare_digest(request.form.get("password", "").encode(), password.encode()):
            session["teacher"] = True
            return redirect(url_for("teacher"))
        flash("Wrong password.")
    rows = store.list() if session.get("teacher") else []
    return render_template("teacher.html", rows=rows)


@app.route("/download/<sid>")
def download(sid):
    require_teacher()
    row = store.get(sid) or abort(404)
    return send_file(io.BytesIO(store.read_file(row["blob"])), as_attachment=True, download_name=row["filename"])


@app.route("/grade/<sid>", methods=["POST"])
def grade(sid):
    require_teacher()
    if not store.get(sid):
        abort(404)
    store.set_marks(sid, request.form.get("marks", "").strip()[:10])
    flash("Marks saved.")
    return redirect(url_for("teacher"))


@app.route("/logout", methods=["POST"])
def logout():
    session.pop("teacher", None)
    return redirect(url_for("submit"))


@app.errorhandler(413)
def too_large(_):
    return "File is too large (max 5 MB). Go back and try again.", 413


if __name__ == "__main__":
    app.run()
