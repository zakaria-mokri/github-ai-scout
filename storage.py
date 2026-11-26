
import json
import sqlite3

from contextlib import contextmanager
from datetime import datetime, timezone, timedelta

from config import DB_PATH


# ============================================================
# GITHUB AI SCOUT v0.3
# Reliable SQLite Storage
# ============================================================


def iso_now():
    return datetime.now(timezone.utc).isoformat()


def connect():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)

    con = sqlite3.connect(
        DB_PATH,
        timeout=30
    )

    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")

    return con


@contextmanager
def transaction():
    """Commit or roll back and close the connection."""
    con = connect()

    try:
        with con:
            yield con
    finally:
        con.close()


# ============================================================
# 1. DATABASE INITIALIZATION AND MIGRATION
# ============================================================

def initialize():
    with transaction() as con:

        con.executescript("""
            CREATE TABLE IF NOT EXISTS watchlists (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                keywords TEXT NOT NULL,
                interval_minutes INTEGER NOT NULL DEFAULT 60,
                enabled INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL,
                last_checked_at TEXT,
                last_error TEXT,
                last_attempt_at TEXT,
                last_success_at TEXT,
                failure_count INTEGER NOT NULL DEFAULT 0,
                last_scan_new INTEGER NOT NULL DEFAULT 0,
                last_scan_candidates INTEGER NOT NULL DEFAULT 0,
                last_scan_partial INTEGER NOT NULL DEFAULT 0,
                next_retry_at TEXT
            );

            CREATE TABLE IF NOT EXISTS discoveries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                watchlist_id INTEGER NOT NULL,
                repo_full_name TEXT NOT NULL,
                repo_url TEXT NOT NULL,
                description TEXT,
                language TEXT,
                stars INTEGER NOT NULL DEFAULT 0,
                repo_created_at TEXT,
                discovered_at TEXT NOT NULL,
                match_score INTEGER NOT NULL,
                match_reason TEXT,
                UNIQUE(watchlist_id, repo_full_name)
            );

            CREATE TABLE IF NOT EXISTS scan_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                watchlist_id INTEGER NOT NULL,
                status TEXT NOT NULL,
                new_count INTEGER NOT NULL DEFAULT 0,
                candidates_count INTEGER NOT NULL DEFAULT 0,
                partial INTEGER NOT NULL DEFAULT 0,
                note TEXT,
                created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_scan_events_watch
                ON scan_events(watchlist_id, id DESC);
            CREATE TABLE IF NOT EXISTS notification_queue (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                watchlist_id INTEGER NOT NULL,
                repo_full_name TEXT NOT NULL,
                repo_url TEXT NOT NULL,
                match_score INTEGER NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending',
                attempts INTEGER NOT NULL DEFAULT 0,
                next_attempt_at TEXT NOT NULL,
                last_error TEXT,
                created_at TEXT NOT NULL,
                sent_at TEXT,
                UNIQUE(watchlist_id, repo_full_name)
            );
            CREATE INDEX IF NOT EXISTS idx_notification_due
                ON notification_queue(status, next_attempt_at);
            CREATE TABLE IF NOT EXISTS analyses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                repo_full_name TEXT NOT NULL,
                purpose TEXT,
                report_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
        """)

        # Safely upgrade older databases.
        existing = {
            row["name"]
            for row in con.execute(
                "PRAGMA table_info(watchlists)"
            )
        }

        new_columns = {
            "last_attempt_at": "TEXT",
            "last_success_at": "TEXT",
            "failure_count": "INTEGER NOT NULL DEFAULT 0",
            "last_scan_new": "INTEGER NOT NULL DEFAULT 0",
            "last_scan_candidates": "INTEGER NOT NULL DEFAULT 0",
            "last_scan_partial": "INTEGER NOT NULL DEFAULT 0",
            "next_retry_at": "TEXT"
        }

        for column, definition in new_columns.items():
            if column not in existing:
                con.execute(
                    f"ALTER TABLE watchlists "
                    f"ADD COLUMN {column} {definition}"
                )

        # Preserve existing scan history.
        con.execute("""
            UPDATE watchlists
            SET last_attempt_at = last_checked_at
            WHERE last_attempt_at IS NULL
              AND last_checked_at IS NOT NULL
        """)

        # Old successful scans can be migrated.
        # Old failed scans cannot establish success.
        con.execute("""
            UPDATE watchlists
            SET last_success_at = last_checked_at
            WHERE last_success_at IS NULL
              AND last_checked_at IS NOT NULL
              AND last_error IS NULL
        """)

        con.execute("""
            UPDATE watchlists
            SET failure_count = 1
            WHERE last_error IS NOT NULL
              AND failure_count = 0
        """)

        # Recover interrupted notification sends after a server restart.
        con.execute("UPDATE notification_queue SET status='pending' WHERE status='sending'")


# ============================================================
# 2. WATCHLIST MANAGEMENT
# ============================================================

def all_watchlists():
    with transaction() as con:
        rows = con.execute(
            "SELECT * FROM watchlists ORDER BY id DESC"
        ).fetchall()

    return [dict(row) for row in rows]


def add_watchlist(keywords, interval):
    with transaction() as con:
        cursor = con.execute(
            """
            INSERT INTO watchlists (
                keywords,
                interval_minutes,
                created_at
            ) VALUES (?, ?, ?)
            """,
            (
                json.dumps(keywords),
                interval,
                iso_now()
            )
        )

        return cursor.lastrowid


def get_watchlist(watchlist_id):
    with transaction() as con:
        row = con.execute(
            "SELECT * FROM watchlists WHERE id = ?",
            (watchlist_id,)
        ).fetchone()

    return dict(row) if row else None


def delete_watchlist(watchlist_id):
    with transaction() as con:

        for table in ("discoveries", "notification_queue", "scan_events"):
            con.execute(f"DELETE FROM {table} WHERE watchlist_id = ?", (watchlist_id,))

        cursor = con.execute(
            "DELETE FROM watchlists WHERE id = ?",
            (watchlist_id,)
        )

        return cursor.rowcount


# ============================================================
# 3. SCAN STATUS TRACKING
# ============================================================

def mark_scan_started(watchlist_id):
    """Record that a scan attempt has started."""
    with transaction() as con:
        con.execute(
            """
            UPDATE watchlists
            SET last_attempt_at = ?
            WHERE id = ?
            """,
            (
                iso_now(),
                watchlist_id
            )
        )


def mark_scan_succeeded(watchlist_id, new_count=0, candidates_count=0, partial=False):
    """Mark a scan as completed; partial coverage remains visible in health."""
    now = iso_now()
    with transaction() as con:
        con.execute("""
            UPDATE watchlists SET last_checked_at=?, last_success_at=?,
            last_attempt_at=?, last_error=NULL, failure_count=0,
            last_scan_new=?, last_scan_candidates=?, last_scan_partial=?,
            next_retry_at=NULL WHERE id=?
        """, (now, now, now, new_count, candidates_count, int(partial), watchlist_id))
        con.execute("""
            INSERT INTO scan_events(watchlist_id,status,new_count,candidates_count,partial,note,created_at)
            VALUES (?,?,?,?,?,?,?)
        """, (watchlist_id, "partial" if partial else "success", new_count,
              candidates_count, int(partial), "GitHub search capped or incomplete" if partial else None, now))


def mark_scan_failed(watchlist_id, error, retry_after=None):
    """Keep last successful time intact and record a later retry for API limits."""
    now = iso_now()
    until = ((datetime.now(timezone.utc) + timedelta(seconds=max(60, int(retry_after))))
             .isoformat() if retry_after is not None else None)
    with transaction() as con:
        con.execute("""
            UPDATE watchlists SET last_attempt_at=?, last_error=?,
            failure_count=failure_count+1, next_retry_at=? WHERE id=?
        """, (now, str(error)[:400], until, watchlist_id))
        con.execute("""
            INSERT INTO scan_events(watchlist_id,status,note,created_at)
            VALUES (?,?,?,?)
        """, (watchlist_id,"failed",str(error)[:400],now))


def update_scan_status(watchlist_id, error=None):
    """
    Backward compatibility with the existing monitor.py.

    The new monitor will use the explicit methods above.
    """
    if error is None:
        mark_scan_succeeded(watchlist_id)
    else:
        mark_scan_failed(watchlist_id, error)


# ============================================================
# 4. DISCOVERY STORAGE
# ============================================================

def insert_discovery(watchlist_id, item):
    with transaction() as con:
        cursor = con.execute(
            """
            INSERT OR IGNORE INTO discoveries (
                watchlist_id,
                repo_full_name,
                repo_url,
                description,
                language,
                stars,
                repo_created_at,
                discovered_at,
                match_score,
                match_reason
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                watchlist_id,
                item["full_name"],
                item["html_url"],
                item.get("description"),
                item.get("language"),
                item.get("stargazers_count", 0),
                item.get("created_at"),
                iso_now(),
                item["match_score"],
                item["match_reason"]
            )
        )

        return cursor.rowcount > 0


def insert_discoveries(watchlist_id, items):
    """
    Insert multiple discoveries in one transaction.

    Returns only newly inserted repositories.
    Useful for efficient background scans.
    """
    added = []

    with transaction() as con:
        for item in items:
            cursor = con.execute(
                """
                INSERT OR IGNORE INTO discoveries (
                    watchlist_id,
                    repo_full_name,
                    repo_url,
                    description,
                    language,
                    stars,
                    repo_created_at,
                    discovered_at,
                    match_score,
                    match_reason
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    watchlist_id,
                    item["full_name"],
                    item["html_url"],
                    item.get("description"),
                    item.get("language"),
                    item.get("stargazers_count", 0),
                    item.get("created_at"),
                    iso_now(),
                    item["match_score"],
                    item["match_reason"]
                )
            )

            if cursor.rowcount > 0:
                added.append(item)

    return added


def discoveries(limit=100):
    with transaction() as con:
        rows = con.execute(
            """
            SELECT d.*, w.keywords
            FROM discoveries d
            LEFT JOIN watchlists w
                ON d.watchlist_id = w.id
            ORDER BY
                d.discovered_at DESC,
                d.match_score DESC
            LIMIT ?
            """,
            (limit,)
        ).fetchall()

    return [dict(row) for row in rows]


# ============================================================
# 5. AI ANALYSIS REPORT STORAGE
# ============================================================

def save_analysis(full_name, purpose, report):
    with transaction() as con:
        con.execute(
            """
            INSERT INTO analyses (
                repo_full_name,
                purpose,
                report_json,
                created_at
            ) VALUES (?, ?, ?, ?)
            """,
            (
                full_name,
                purpose,
                json.dumps(report),
                iso_now()
            )
        )


def history(limit=30):
    with transaction() as con:
        rows = con.execute(
            """
            SELECT *
            FROM analyses
            ORDER BY id DESC
            LIMIT ?
            """,
            (limit,)
        ).fetchall()

    return [
        {
            **dict(row),
            "report": json.loads(row["report_json"])
        }
        for row in rows
    ]


# ============================================================
# 6. MONITORING HEALTH & DURABLE NOTIFICATION QUEUE
# ============================================================

def monitor_summary():
    with transaction() as con:
        stats = con.execute("""
            SELECT (SELECT COUNT(*) FROM watchlists WHERE enabled=1) AS watchlists,
                   (SELECT COUNT(*) FROM discoveries) AS discoveries,
                   (SELECT COUNT(*) FROM discoveries
                    WHERE discovered_at >= ?) AS discoveries_24h,
                   (SELECT COUNT(*) FROM watchlists WHERE last_error IS NOT NULL) AS failing,
                   (SELECT COUNT(*) FROM notification_queue WHERE status='pending') AS pending_alerts,
                   (SELECT COUNT(*) FROM notification_queue WHERE status='sent') AS sent_alerts
        """, ((datetime.now(timezone.utc) - timedelta(days=1)).isoformat(),)).fetchone()
        events = con.execute("""
            SELECT e.*, w.keywords FROM scan_events e
            LEFT JOIN watchlists w ON e.watchlist_id=w.id
            ORDER BY e.id DESC LIMIT 25
        """).fetchall()
    return {"stats": dict(stats), "events": [dict(e) for e in events]}


def queue_alerts(watchlist_id, items, threshold=55, limit=5):
    """Queue only new qualifying discoveries; survives application restarts."""
    queued = 0
    with transaction() as con:
        for item in sorted(items, key=lambda x: x['match_score'], reverse=True):
            if queued >= limit:
                break
            if item['match_score'] < threshold:
                continue
            now = iso_now()
            cur = con.execute("""
                INSERT OR IGNORE INTO notification_queue
                (watchlist_id,repo_full_name,repo_url,match_score,next_attempt_at,created_at)
                VALUES (?,?,?,?,?,?)
            """, (watchlist_id,item['full_name'],item['html_url'],
                  item['match_score'],now,now))
            queued += cur.rowcount
    return queued


def claim_due_alerts(limit=5):
    """Atomically take pending messages for one process to send."""
    now=iso_now()
    with transaction() as con:
        rows=con.execute("""
            SELECT * FROM notification_queue
            WHERE status='pending' AND next_attempt_at <= ?
            ORDER BY id ASC LIMIT ?
        """, (now,limit)).fetchall()
        for row in rows:
            con.execute("UPDATE notification_queue SET status='sending' WHERE id=?", (row['id'],))
    return [dict(row) for row in rows]


def mark_alert_sent(alert_id):
    with transaction() as con:
        con.execute("""UPDATE notification_queue SET status='sent',
                       sent_at=?, last_error=NULL WHERE id=?""", (iso_now(), alert_id))


def mark_alert_failed(alert_id, error, retry_after=None):
    with transaction() as con:
        row=con.execute("SELECT attempts FROM notification_queue WHERE id=?",(alert_id,)).fetchone()
        if not row: return
        attempts=row['attempts']+1
        delay = max(60, int(retry_after)) if retry_after else min(21600, 60 * (2 ** min(attempts,8)))
        next_at=(datetime.now(timezone.utc)+timedelta(seconds=delay)).isoformat()
        status='failed' if attempts >= 8 else 'pending'
        con.execute("""UPDATE notification_queue SET status=?, attempts=?,
                       last_error=?, next_attempt_at=? WHERE id=?""",
                    (status,attempts,str(error)[:250],next_at,alert_id))
