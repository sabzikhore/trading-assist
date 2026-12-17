"""SQLite helper for the dashboard backend.
Creates two tables if they do not exist:
- settings(id INTEGER PRIMARY KEY CHECK (id = 1), capital REAL, risk INTEGER)
- agents(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, path TEXT, enabled INTEGER)
"""
import sqlite3
from flask import g

def get_db(app):
    if 'db' not in g:
        g.db = sqlite3.connect(app.config["DATABASE"])
        g.db.row_factory = sqlite3.Row
    return g.db

def init_db(app):
    with app.app_context():
        db = get_db(app)
        # settings table – singleton row with id=1
        db.execute('''
            CREATE TABLE IF NOT EXISTS settings (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                capital REAL NOT NULL,
                risk INTEGER NOT NULL
            );
        ''')
        # agents table – one row per agent
        db.execute('''
            CREATE TABLE IF NOT EXISTS agents (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                path TEXT NOT NULL,
                enabled INTEGER NOT NULL CHECK (enabled IN (0,1))
            );
        ''')
        # Ensure a default settings row exists
        cur = db.execute('SELECT COUNT(*) AS cnt FROM settings')
        if cur.fetchone()['cnt'] == 0:
            db.execute('INSERT INTO settings (id, capital, risk) VALUES (1, 100000.0, 20)')
        db.commit()
