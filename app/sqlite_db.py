"""SQLite layer: companies, users, plan usage. One file, WAL mode."""
from __future__ import annotations

import os
import sqlite3
import threading
from pathlib import Path

DATA_DIR = Path(os.environ.get("P2P_DATA_DIR", Path(__file__).resolve().parents[1] / "data"))
DB_PATH = DATA_DIR / "saas.sqlite3"

PLANS = {
    "trial": {"label": "Pro Trial", "upload_limit": 100, "price": "Free for 14 days"},
    "pro": {"label": "Pro", "upload_limit": 1000, "price": "R1,499 / month"},
    "enterprise": {"label": "Enterprise", "upload_limit": None, "price": "Talk to us"},
}

_LOCK = threading.Lock()
_conn: sqlite3.Connection | None = None


def _connect() -> sqlite3.Connection:
    global _conn
    if _conn is None:
        DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        _conn = sqlite3.connect(str(DB_PATH), check_same_thread=False)
        _conn.row_factory = sqlite3.Row
        _conn.execute("PRAGMA journal_mode=WAL")
        _conn.execute("""CREATE TABLE IF NOT EXISTS companies(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            plan TEXT NOT NULL DEFAULT 'trial',
            created_at TEXT NOT NULL DEFAULT (datetime('now')))""")
        _conn.execute("""CREATE TABLE IF NOT EXISTS users(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            company_id INTEGER NOT NULL REFERENCES companies(id),
            email TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL DEFAULT 'admin',
            created_at TEXT NOT NULL DEFAULT (datetime('now')))""")
        _conn.execute("""CREATE TABLE IF NOT EXISTS usage(
            company_id INTEGER NOT NULL,
            month TEXT NOT NULL,
            uploads INTEGER NOT NULL DEFAULT 0,
            PRIMARY KEY (company_id, month))""")
    return _conn


def run(sql: str, params: tuple = ()) -> sqlite3.Cursor:
    with _LOCK:
        cur = _connect().execute(sql, params)
        _connect().commit()
        return cur


def query(sql: str, params: tuple = ()) -> list[dict]:
    with _LOCK:
        rows = _connect().execute(sql, params).fetchall()
    return [dict(r) for r in rows]


# ---------------------------------------------------------------- companies
def create_company(name: str, plan: str = "trial") -> int:
    cur = run("INSERT INTO companies(name, plan) VALUES (?, ?)", (name, plan))
    return int(cur.lastrowid)


def get_company(company_id: int) -> dict | None:
    r = query("SELECT * FROM companies WHERE id = ?", (company_id,))
    return r[0] if r else None


def set_plan(company_id: int, plan: str) -> None:
    run("UPDATE companies SET plan = ? WHERE id = ?", (plan, company_id))


# ---------------------------------------------------------------- users
def create_user(company_id: int, email: str, password_hash: str, role: str = "admin") -> int:
    cur = run("INSERT INTO users(company_id, email, password_hash, role) VALUES (?, ?, ?, ?)",
              (company_id, email.lower(), password_hash, role))
    return int(cur.lastrowid)


def get_user_by_email(email: str) -> dict | None:
    r = query("SELECT * FROM users WHERE email = ?", (email.lower(),))
    return r[0] if r else None


def get_user(user_id: int) -> dict | None:
    r = query("SELECT * FROM users WHERE id = ?", (user_id,))
    return r[0] if r else None


# ---------------------------------------------------------------- usage / billing
def _month() -> str:
    import datetime
    return datetime.datetime.utcnow().strftime("%Y-%m")


def get_usage(company_id: int) -> dict:
    r = query("SELECT uploads FROM usage WHERE company_id = ? AND month = ?",
              (company_id, _month()))
    uploads = r[0]["uploads"] if r else 0
    company = get_company(company_id) or {}
    plan = PLANS.get(company.get("plan", "trial"), PLANS["trial"])
    return {
        "month": _month(), "uploads": uploads,
        "upload_limit": plan["upload_limit"],
        "plan": company.get("plan", "trial"), "plan_label": plan["label"],
        "plan_price": plan["price"],
    }


def count_upload(company_id: int) -> None:
    run("""INSERT INTO usage(company_id, month, uploads) VALUES (?, ?, 1)
           ON CONFLICT(company_id, month) DO UPDATE SET uploads = uploads + 1""",
        (company_id, _month()))
