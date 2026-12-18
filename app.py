import os
import sqlite3
from contextlib import contextmanager
from datetime import date
from flask import Flask, request, jsonify, render_template

app = Flask(__name__)
DB = os.getenv("DB_PATH", os.path.join(os.path.dirname(__file__), "tasks.db"))
PRIORITIES = {"Düşük", "Orta", "Yüksek"}


@contextmanager
def connect():
    connection = sqlite3.connect(DB, timeout=10)
    connection.row_factory = sqlite3.Row
    try:
        with connection:
            connection.execute("""CREATE TABLE IF NOT EXISTS tasks (
                id INTEGER PRIMARY KEY, title TEXT NOT NULL,
                priority TEXT NOT NULL DEFAULT 'Orta', due TEXT DEFAULT '',
                done INTEGER NOT NULL DEFAULT 0)""")
            yield connection
    finally:
        connection.close()


def payload():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ValueError("JSON nesnesi gönderiniz.")
    return data


def validate(data, existing=None):
    old = existing or {"title": "", "priority": "Orta", "due": "", "done": 0}
    title = data.get("title", old["title"])
    if not isinstance(title, str) or not title.strip() or len(title.strip()) > 200:
        raise ValueError("Görev başlığı 1–200 karakter olmalıdır.")
    priority = data.get("priority", old["priority"])
    if not isinstance(priority, str) or priority not in PRIORITIES:
        raise ValueError("Öncelik Düşük, Orta veya Yüksek olmalıdır.")
    due = data.get("due", old["due"])
    if not isinstance(due, str):
        raise ValueError("Tarih YYYY-AA-GG biçiminde olmalıdır.")
    if due:
        try:
            parsed = date.fromisoformat(due)
            if parsed.isoformat() != due:
                raise ValueError
        except ValueError:
            raise ValueError("Geçerli bir teslim tarihi giriniz (YYYY-AA-GG).")
    done = data.get("done", bool(old["done"]))
    if not isinstance(done, bool):
        raise ValueError("Tamamlanma durumu true veya false olmalıdır.")
    return title.strip(), priority, due, int(done)


@app.errorhandler(sqlite3.Error)
def db_error(error):
    app.logger.error("Veritabanı hatası: %s", error)
    return jsonify(error="Veritabanı geçici olarak kullanılamıyor."), 503


@app.get("/")
def home():
    return render_template("index.html")


@app.get("/health")
def health():
    with connect() as c:
        c.execute("SELECT 1").fetchone()
    return jsonify(status="ok", model=os.getenv("CLOUD_MODEL", "local"))


@app.route("/api/tasks", methods=["GET", "POST"])
def tasks():
    if request.method == "GET":
        with connect() as c:
            return jsonify([dict(row) for row in c.execute("SELECT * FROM tasks ORDER BY id DESC")])
    try:
        title, priority, due, done = validate(payload())
    except ValueError as error:
        return jsonify(error=str(error)), 400
    with connect() as c:
        cur = c.execute("INSERT INTO tasks(title, priority, due, done) VALUES (?, ?, ?, ?)",
                        (title, priority, due, done))
        return jsonify(id=cur.lastrowid, title=title), 201


@app.route("/api/tasks/<int:id>", methods=["PATCH", "DELETE"])
def task(id):
    with connect() as c:
        row = c.execute("SELECT * FROM tasks WHERE id=?", (id,)).fetchone()
        if row is None:
            return jsonify(error="Görev bulunamadı"), 404
        if request.method == "DELETE":
            c.execute("DELETE FROM tasks WHERE id=?", (id,))
            return "", 204
        try:
            title, priority, due, done = validate(payload(), dict(row))
        except ValueError as error:
            return jsonify(error=str(error)), 400
        c.execute("UPDATE tasks SET title=?, priority=?, due=?, done=? WHERE id=?",
                  (title, priority, due, done, id))
        return jsonify(status="ok")


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", 5000)))
