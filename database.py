import sqlite3
import os
from datetime import datetime, timezone

DB_PATH = os.path.join(os.path.dirname(__file__), "portfolios.db")
DEFAULT_TIMEZONE = "America/Los_Angeles"
DEFAULT_SUMMARY_HOUR = 6
DEFAULT_SUMMARY_MINUTE = 31


def get_connection():
    return sqlite3.connect(DB_PATH)


def _add_column_if_missing(conn, table: str, column: str, coltype: str) -> None:
    existing = {row[1] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}
    if column not in existing:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {coltype}")


def init_db():
    with get_connection() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS users (
                chat_id TEXT PRIMARY KEY,
                tickers TEXT
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS portfolios (
                id       INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id  INTEGER NOT NULL,
                ticker   TEXT    NOT NULL,
                UNIQUE(user_id, ticker)
            )
        """)
        # shares/avg_cost are NULL for a plain watchlist ticker; set once the
        # user records a buy via record_buy(). Average-cost only, no lot ledger.
        _add_column_if_missing(conn, "portfolios", "shares", "REAL")
        _add_column_if_missing(conn, "portfolios", "avg_cost", "REAL")

        # One-time migration from legacy users.tickers → portfolios
        count = conn.execute("SELECT COUNT(*) FROM portfolios").fetchone()[0]
        if count == 0:
            rows = conn.execute("SELECT chat_id, tickers FROM users").fetchall()
            for chat_id, tickers_str in rows:
                if not tickers_str:
                    continue
                for ticker in tickers_str.split(","):
                    ticker = ticker.strip().upper()
                    if ticker:
                        conn.execute(
                            "INSERT OR IGNORE INTO portfolios (user_id, ticker) VALUES (?, ?)",
                            (int(chat_id), ticker),
                        )
        conn.execute("""
            CREATE TABLE IF NOT EXISTS news_cache (
                ticker     TEXT PRIMARY KEY,
                last_link  TEXT,
                last_title TEXT
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS user_settings (
                user_id           INTEGER PRIMARY KEY,
                timezone          TEXT    NOT NULL DEFAULT 'America/Los_Angeles',
                summary_hour      INTEGER NOT NULL DEFAULT 6,
                summary_minute    INTEGER NOT NULL DEFAULT 31,
                alerts_enabled    INTEGER NOT NULL DEFAULT 1,
                last_summary_date TEXT
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS news_history (
                id            INTEGER PRIMARY KEY AUTOINCREMENT,
                ticker        TEXT    NOT NULL,
                link          TEXT    NOT NULL,
                title         TEXT    NOT NULL,
                is_premium    INTEGER NOT NULL DEFAULT 0,
                first_seen_at TEXT    NOT NULL,
                UNIQUE(ticker, link, title)
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS price_alerts (
                id           INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id      INTEGER NOT NULL,
                ticker       TEXT    NOT NULL,
                direction    TEXT    NOT NULL CHECK(direction IN ('above', 'below')),
                target_price REAL    NOT NULL,
                active       INTEGER NOT NULL DEFAULT 1,
                created_at   TEXT    NOT NULL,
                triggered_at TEXT
            )
        """)
        conn.commit()


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def add_ticker(user_id: int, ticker: str) -> bool:
    """Returns True if inserted, False if already existed."""
    ticker = ticker.upper()
    with get_connection() as conn:
        cursor = conn.execute(
            "INSERT OR IGNORE INTO portfolios (user_id, ticker) VALUES (?, ?)",
            (user_id, ticker),
        )
        conn.commit()
        return cursor.rowcount > 0


def remove_ticker(user_id: int, ticker: str) -> bool:
    """Returns True if deleted, False if it wasn't in the portfolio."""
    ticker = ticker.upper()
    with get_connection() as conn:
        cursor = conn.execute(
            "DELETE FROM portfolios WHERE user_id = ? AND ticker = ?",
            (user_id, ticker),
        )
        conn.commit()
        return cursor.rowcount > 0


def get_portfolio(user_id: int) -> list[str]:
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT ticker FROM portfolios WHERE user_id = ? ORDER BY ticker",
            (user_id,),
        ).fetchall()
    return [row[0] for row in rows]


def get_portfolio_with_positions(user_id: int) -> list[dict]:
    """Every tracked ticker with its position, if any. shares/avg_cost are None for a plain watchlist ticker."""
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT ticker, shares, avg_cost FROM portfolios WHERE user_id = ? ORDER BY ticker",
            (user_id,),
        ).fetchall()
    return [{"ticker": row[0], "shares": row[1], "avg_cost": row[2]} for row in rows]


def get_positions(user_id: int) -> list[dict]:
    """Only tickers with a tracked position (shares > 0)."""
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT ticker, shares, avg_cost FROM portfolios
            WHERE user_id = ? AND shares IS NOT NULL AND shares > 0
            ORDER BY ticker
            """,
            (user_id,),
        ).fetchall()
    return [{"ticker": row[0], "shares": row[1], "avg_cost": row[2]} for row in rows]


def record_buy(user_id: int, ticker: str, shares: float, price: float) -> dict:
    """Adds shares to a position using weighted-average cost. Adds the ticker to the portfolio if new."""
    ticker = ticker.upper()
    with get_connection() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO portfolios (user_id, ticker) VALUES (?, ?)",
            (user_id, ticker),
        )
        row = conn.execute(
            "SELECT shares, avg_cost FROM portfolios WHERE user_id = ? AND ticker = ?",
            (user_id, ticker),
        ).fetchone()
        existing_shares = row[0] or 0.0
        existing_cost = row[1] or 0.0
        new_shares = existing_shares + shares
        new_avg_cost = ((existing_shares * existing_cost) + (shares * price)) / new_shares
        conn.execute(
            "UPDATE portfolios SET shares = ?, avg_cost = ? WHERE user_id = ? AND ticker = ?",
            (new_shares, new_avg_cost, user_id, ticker),
        )
        conn.commit()
    return {"shares": new_shares, "avg_cost": new_avg_cost}


def record_sell(user_id: int, ticker: str, shares: float) -> dict | None:
    """Reduces a tracked position by `shares`. Returns None if not enough shares are held."""
    ticker = ticker.upper()
    with get_connection() as conn:
        row = conn.execute(
            "SELECT shares, avg_cost FROM portfolios WHERE user_id = ? AND ticker = ?",
            (user_id, ticker),
        ).fetchone()
        held = (row[0] or 0.0) if row else 0.0
        avg_cost = row[1] if row else None
        if held - shares < -1e-9:
            return None
        remaining = max(0.0, held - shares)
        if remaining <= 0:
            conn.execute(
                "UPDATE portfolios SET shares = NULL, avg_cost = NULL WHERE user_id = ? AND ticker = ?",
                (user_id, ticker),
            )
        else:
            conn.execute(
                "UPDATE portfolios SET shares = ? WHERE user_id = ? AND ticker = ?",
                (remaining, user_id, ticker),
            )
        conn.commit()
    return {"shares_sold": shares, "avg_cost": avg_cost, "remaining_shares": remaining}


def get_all_users() -> list[int]:
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT DISTINCT user_id FROM portfolios"
        ).fetchall()
    return [row[0] for row in rows]


def get_all_tickers() -> list[str]:
    """Returns all distinct tickers across all portfolios."""
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT DISTINCT ticker FROM portfolios ORDER BY ticker"
        ).fetchall()
    return [row[0] for row in rows]


def get_users_for_ticker(ticker: str) -> list[int]:
    """Returns all user_ids who have this ticker in their portfolio."""
    ticker = ticker.upper()
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT DISTINCT user_id FROM portfolios WHERE ticker = ?",
            (ticker,),
        ).fetchall()
    return [row[0] for row in rows]


def get_last_news(ticker: str) -> dict | None:
    """Returns {last_link, last_title} or None if no row exists yet."""
    ticker = ticker.upper()
    with get_connection() as conn:
        row = conn.execute(
            "SELECT last_link, last_title FROM news_cache WHERE ticker = ?",
            (ticker,),
        ).fetchone()
    if row is None:
        return None
    return {"last_link": row[0], "last_title": row[1]}


def set_last_news(ticker: str, link: str, title: str) -> None:
    """Upserts the cached headline for a ticker."""
    ticker = ticker.upper()
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO news_cache (ticker, last_link, last_title)
            VALUES (?, ?, ?)
            ON CONFLICT(ticker) DO UPDATE SET last_link=excluded.last_link, last_title=excluded.last_title
            """,
            (ticker, link, title),
        )
        conn.commit()


def record_news_article(ticker: str, link: str, title: str, is_premium: bool = False) -> bool:
    """Returns True if this ticker/article combination was newly inserted."""
    ticker = ticker.upper()
    with get_connection() as conn:
        cursor = conn.execute(
            """
            INSERT OR IGNORE INTO news_history (ticker, link, title, is_premium, first_seen_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (ticker, link or "", title or "", int(is_premium), _utc_now_iso()),
        )
        conn.commit()
        return cursor.rowcount > 0


def get_recent_news_history(ticker: str, limit: int = 5) -> list[dict]:
    ticker = ticker.upper()
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT title, link, is_premium, first_seen_at
            FROM news_history
            WHERE ticker = ?
            ORDER BY first_seen_at DESC, id DESC
            LIMIT ?
            """,
            (ticker, limit),
        ).fetchall()
    return [
        {"title": row[0], "link": row[1], "is_premium": bool(row[2]), "first_seen_at": row[3]}
        for row in rows
    ]


def get_user_settings(user_id: int) -> dict:
    with get_connection() as conn:
        conn.execute(
            """
            INSERT OR IGNORE INTO user_settings
                (user_id, timezone, summary_hour, summary_minute, alerts_enabled)
            VALUES (?, ?, ?, ?, 1)
            """,
            (user_id, DEFAULT_TIMEZONE, DEFAULT_SUMMARY_HOUR, DEFAULT_SUMMARY_MINUTE),
        )
        conn.commit()
        row = conn.execute(
            """
            SELECT timezone, summary_hour, summary_minute, alerts_enabled, last_summary_date
            FROM user_settings
            WHERE user_id = ?
            """,
            (user_id,),
        ).fetchone()
    return {
        "timezone": row[0],
        "summary_hour": row[1],
        "summary_minute": row[2],
        "alerts_enabled": bool(row[3]),
        "last_summary_date": row[4],
    }


def set_summary_time(user_id: int, hour: int, minute: int) -> None:
    get_user_settings(user_id)
    with get_connection() as conn:
        conn.execute(
            "UPDATE user_settings SET summary_hour = ?, summary_minute = ? WHERE user_id = ?",
            (hour, minute, user_id),
        )
        conn.commit()


def set_user_timezone(user_id: int, tz_name: str) -> None:
    get_user_settings(user_id)
    with get_connection() as conn:
        conn.execute(
            "UPDATE user_settings SET timezone = ? WHERE user_id = ?",
            (tz_name, user_id),
        )
        conn.commit()


def set_user_alerts_enabled(user_id: int, enabled: bool) -> None:
    get_user_settings(user_id)
    with get_connection() as conn:
        conn.execute(
            "UPDATE user_settings SET alerts_enabled = ? WHERE user_id = ?",
            (int(enabled), user_id),
        )
        conn.commit()


def mark_summary_sent(user_id: int, local_date: str) -> None:
    get_user_settings(user_id)
    with get_connection() as conn:
        conn.execute(
            "UPDATE user_settings SET last_summary_date = ? WHERE user_id = ?",
            (local_date, user_id),
        )
        conn.commit()


def add_price_alert(user_id: int, ticker: str, direction: str, target_price: float) -> int:
    ticker = ticker.upper()
    direction = direction.lower()
    with get_connection() as conn:
        cursor = conn.execute(
            """
            INSERT INTO price_alerts (user_id, ticker, direction, target_price, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (user_id, ticker, direction, target_price, _utc_now_iso()),
        )
        conn.commit()
        return int(cursor.lastrowid)


def get_active_price_alerts() -> list[dict]:
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT id, user_id, ticker, direction, target_price
            FROM price_alerts
            WHERE active = 1
            ORDER BY id
            """
        ).fetchall()
    return [
        {"id": row[0], "user_id": row[1], "ticker": row[2], "direction": row[3], "target_price": row[4]}
        for row in rows
    ]


def get_price_alerts_for_user(user_id: int, include_inactive: bool = False) -> list[dict]:
    query = """
        SELECT id, ticker, direction, target_price, active, created_at, triggered_at
        FROM price_alerts
        WHERE user_id = ?
    """
    params: tuple = (user_id,)
    if not include_inactive:
        query += " AND active = 1"
    query += " ORDER BY active DESC, id"
    with get_connection() as conn:
        rows = conn.execute(query, params).fetchall()
    return [
        {
            "id": row[0],
            "ticker": row[1],
            "direction": row[2],
            "target_price": row[3],
            "active": bool(row[4]),
            "created_at": row[5],
            "triggered_at": row[6],
        }
        for row in rows
    ]


def deactivate_price_alert(user_id: int, alert_id: int) -> bool:
    with get_connection() as conn:
        cursor = conn.execute(
            "UPDATE price_alerts SET active = 0 WHERE user_id = ? AND id = ? AND active = 1",
            (user_id, alert_id),
        )
        conn.commit()
        return cursor.rowcount > 0


def deactivate_all_price_alerts(user_id: int) -> int:
    with get_connection() as conn:
        cursor = conn.execute(
            "UPDATE price_alerts SET active = 0 WHERE user_id = ? AND active = 1",
            (user_id,),
        )
        conn.commit()
        return cursor.rowcount


def mark_price_alert_triggered(alert_id: int) -> None:
    with get_connection() as conn:
        conn.execute(
            "UPDATE price_alerts SET active = 0, triggered_at = ? WHERE id = ?",
            (_utc_now_iso(), alert_id),
        )
        conn.commit()


if __name__ == "__main__":
    init_db()
    TEST_USER = 999999

    assert add_ticker(TEST_USER, "aapl") is True
    assert add_ticker(TEST_USER, "AAPL") is False  # duplicate
    assert add_ticker(TEST_USER, "TSLA") is True

    portfolio = get_portfolio(TEST_USER)
    assert portfolio == ["AAPL", "TSLA"], f"Got: {portfolio}"

    assert TEST_USER in get_all_users()

    assert remove_ticker(TEST_USER, "AAPL") is True
    assert remove_ticker(TEST_USER, "AAPL") is False  # already gone

    portfolio = get_portfolio(TEST_USER)
    assert portfolio == ["TSLA"], f"Got: {portfolio}"

    remove_ticker(TEST_USER, "TSLA")
    print("database.py: all tests passed")
