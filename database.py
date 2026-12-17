import sqlite3
from contextlib import closing

from flask import current_app, g


def init_db(path):
    with closing(sqlite3.connect(path)) as conn, conn:
        c = conn.cursor()
        c.execute('''CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY, name TEXT)''')
        c.execute('''CREATE TABLE IF NOT EXISTS tags (id INTEGER PRIMARY KEY, name TEXT, shortcut TEXT)''')
        c.execute('''CREATE TABLE IF NOT EXISTS documents (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            filename TEXT,
            content TEXT
        )''')
        c.execute('''CREATE TABLE IF NOT EXISTS annotations (
            document_id INTEGER,
            global_index INTEGER,
            user_id INTEGER,
            word TEXT,
            word_m2 TEXT,
            word_m1 TEXT,
            word_p1 TEXT,
            word_p2 TEXT,
            tag TEXT,
            PRIMARY KEY (document_id, global_index, user_id)
        )''')
        c.execute('''CREATE TABLE IF NOT EXISTS relations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            document_id INTEGER,
            user_id INTEGER,
            sentence_idx INTEGER,
            from_idx INTEGER,
            to_idx INTEGER,
            relation_type TEXT
        )''')
        c.execute("SELECT count(*) FROM users")
        if c.fetchone()[0] == 0:
            c.execute("INSERT INTO users (id, name) VALUES (1, 'Annotator A'), (2, 'Annotator B')")
        c.execute("SELECT count(*) FROM tags")
        if c.fetchone()[0] == 0:
            c.execute("INSERT INTO tags (name, shortcut) VALUES ('O', '1'), ('B-NG', '2'), ('I-NG', '3')")


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(current_app.config["DATABASE"])
        g.db.row_factory = sqlite3.Row
    return g.db


def close_db(error=None):
    connection = g.pop("db", None)
    if connection is not None:
        connection.close()
