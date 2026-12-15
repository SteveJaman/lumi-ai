"""One way to open Lumi's SQLite files (v1.0.1): WAL, so readers don't block the writer
(the web server reads users.db while a login writes it; the Duet worker writes while the
Tasks drawer reads), synchronous=NORMAL (safe with WAL) and a busy timeout instead of an
immediate "database is locked". An in-memory database or a file system that refuses WAL
keeps its default journal; that's not an error."""

import sqlite3

BUSY_TIMEOUT_MS = 5000


def connect(path, **kwargs) -> sqlite3.Connection:
    kwargs.setdefault("timeout", BUSY_TIMEOUT_MS / 1000)
    conn = sqlite3.connect(path, **kwargs)
    tune(conn)
    return conn


def tune(conn: sqlite3.Connection) -> str:
    """Apply the pragmas to an open connection; returns the journal mode in use."""
    mode = ""
    try:
        mode = str(conn.execute("PRAGMA journal_mode=WAL").fetchone()[0]).lower()
        if mode == "wal":
            conn.execute("PRAGMA synchronous=NORMAL")
        conn.execute(f"PRAGMA busy_timeout={BUSY_TIMEOUT_MS}")
    except sqlite3.Error:
        pass
    return mode
