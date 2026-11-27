import os
import psycopg2
import psycopg2.extras
from functools import wraps
from flask import (Flask, render_template, request, redirect,
                   url_for, session, flash)
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "dev-only-change-me")


def get_db():
    return psycopg2.connect(
        host=os.environ.get("DB_HOST", "127.0.0.1"),
        port=os.environ.get("DB_PORT", "5432"),
        dbname=os.environ.get("DB_NAME", "noticeboard"),
        user=os.environ.get("DB_USER", "nbuser"),
        password=os.environ.get("DB_PASSWORD", ""),
        connect_timeout=3,
    )


def login_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if "user" not in session:
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return wrapper


@app.route("/")
def index():
    conn = get_db()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    cur.execute("SELECT * FROM announcements ORDER BY created_at DESC")
    items = cur.fetchall()
    conn.close()
    return render_template("index.html", items=items)


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        conn = get_db()
        cur = conn.cursor()
        cur.execute("SELECT password_hash FROM users WHERE username=%s",
                    (request.form["username"],))
        row = cur.fetchone()
        conn.close()
        if row and check_password_hash(row[0], request.form["password"]):
            session["user"] = request.form["username"]
            return redirect(url_for("index"))
        flash("Invalid username or password")
    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("index"))


@app.route("/add", methods=["GET", "POST"])
@login_required
def add():
    if request.method == "POST":
        conn = get_db()
        cur = conn.cursor()
        cur.execute(
            "INSERT INTO announcements (title, body, course, author) "
            "VALUES (%s, %s, %s, %s)",
            (request.form["title"], request.form["body"],
             request.form.get("course", ""), session["user"]))
        conn.commit()
        conn.close()
        return redirect(url_for("index"))
    return render_template("add.html")


@app.route("/delete/<int:ann_id>", methods=["POST"])
@login_required
def delete(ann_id):
    conn = get_db()
    cur = conn.cursor()
    cur.execute("DELETE FROM announcements WHERE id=%s", (ann_id,))
    conn.commit()
    conn.close()
    return redirect(url_for("index"))


@app.route("/health")
def health():
    return "ok", 200


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8000)
