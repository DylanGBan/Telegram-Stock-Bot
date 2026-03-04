import sqlite3
import os

DB_PATH = os.path.join(os.path.dirname(__file__), "portfolios.db")


def get_connection():
    return sqlite3.connect(DB_PATH)


def init_db():
    with get_connection() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS portfolios (
                id       INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id  INTEGER NOT NULL,
                ticker   TEXT    NOT NULL,
                UNIQUE(user_id, ticker)
            )
        """)
        conn.commit()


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


def get_all_users() -> list[int]:
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT DISTINCT user_id FROM portfolios"
        ).fetchall()
    return [row[0] for row in rows]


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
