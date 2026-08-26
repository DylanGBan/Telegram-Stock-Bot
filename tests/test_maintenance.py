import os
import sqlite3
import textwrap
from unittest.mock import patch

import maintenance


# --- mask_secret_like / _mask ---

def test_mask_secret_like_masks_telegram_token():
    text = "url: https://api.telegram.org/bot123456789:FAKEtoken00000000000000000000000000/sendMessage"
    masked = maintenance.mask_secret_like(text)
    assert "FAKEtoken00000000000000000000000000" not in masked
    assert "1234" in masked and "sendMessage" in masked


def test_mask_secret_like_masks_openai_key():
    text = "key=sk-FAKEkeyFORTESTINGDONOTUSE0000000000"
    masked = maintenance.mask_secret_like(text)
    assert "FAKEkeyFORTESTING" not in masked


def test_mask_secret_like_leaves_normal_text_alone():
    assert maintenance.mask_secret_like("AAPL: $263.75") == "AAPL: $263.75"


# --- check_tests ---

@patch("maintenance.subprocess.run")
def test_check_tests_reports_pass(mock_run):
    mock_run.return_value.returncode = 0
    mock_run.return_value.stdout = "5 passed in 1.2s"
    mock_run.return_value.stderr = ""
    result = maintenance.check_tests(repo_root="/tmp")
    assert result["passed"] is True
    assert result["exit_code"] == 0


@patch("maintenance.subprocess.run")
def test_check_tests_reports_failure(mock_run):
    mock_run.return_value.returncode = 1
    mock_run.return_value.stdout = "1 failed, 4 passed"
    mock_run.return_value.stderr = ""
    result = maintenance.check_tests(repo_root="/tmp")
    assert result["passed"] is False
    assert "failed" in result["summary"]


# --- check_systemd_health ---

@patch("maintenance._run")
def test_check_systemd_health_parses_props_and_masks_errors(mock_run):
    def side_effect(cmd, cwd=None, timeout=30):
        if cmd[0] == "systemctl":
            return "ActiveState=active\nSubState=running\nNRestarts=2\n", 0
        if cmd[0] == "journalctl":
            return "Traceback (most recent call last):\nERROR token=123456789:FAKEtoken00000000000000000000000000\n", 0
        return "", 0

    mock_run.side_effect = side_effect
    result = maintenance.check_systemd_health()
    assert result["active_state"] == "active"
    assert result["restarts"] == 2
    assert result["error_line_count"] == 2
    assert all("FAKEtoken00000000000000000000000000" not in line for line in result["sample_errors"])


# --- check_dependency_drift ---

def test_check_dependency_drift_flags_loose_pins(tmp_path):
    (tmp_path / "requirements.txt").write_text(
        "python-telegram-bot[job-queue]==20.7\nopenai>=1.0.0\nyfinance>=0.2.36\npython-dotenv\n"
    )
    with patch("maintenance._run") as mock_run:
        mock_run.return_value = (
            '[{"name": "openai", "version": "2.24.0"}, '
            '{"name": "yfinance", "version": "1.2.0"}, '
            '{"name": "python-telegram-bot", "version": "20.7"}, '
            '{"name": "python-dotenv", "version": "1.2.2"}]',
            0,
        )
        result = maintenance.check_dependency_drift(repo_root=str(tmp_path))

    drifted_names = {d["name"] for d in result["drifted"]}
    assert "openai" in drifted_names
    assert "yfinance" in drifted_names
    assert "python-telegram-bot" not in drifted_names  # pinned with ==, matches installed


def test_check_dependency_drift_flags_undeclared_transitive_import(tmp_path):
    (tmp_path / "requirements.txt").write_text("yfinance>=0.2.36\n")
    (tmp_path / "stock_utils.py").write_text("import pandas as pd\n")
    with patch("maintenance._run") as mock_run:
        mock_run.return_value = (
            '[{"name": "yfinance", "version": "1.2.0"}, {"name": "pandas", "version": "3.0.1"}]',
            0,
        )
        result = maintenance.check_dependency_drift(repo_root=str(tmp_path))

    modules = {d["module"] for d in result["undeclared_transitive"]}
    assert "pandas" in modules


# --- check_database_hygiene ---

def _build_test_db(path):
    conn = sqlite3.connect(path)
    conn.execute("CREATE TABLE users (chat_id TEXT PRIMARY KEY, tickers TEXT)")
    conn.execute("CREATE TABLE portfolios (id INTEGER PRIMARY KEY, user_id INTEGER, ticker TEXT)")
    conn.execute("CREATE TABLE news_cache (ticker TEXT PRIMARY KEY, last_link TEXT, last_title TEXT)")
    conn.execute("CREATE TABLE user_settings (user_id INTEGER PRIMARY KEY)")
    conn.execute("CREATE TABLE news_history (id INTEGER PRIMARY KEY, ticker TEXT, first_seen_at TEXT)")
    conn.execute("CREATE TABLE price_alerts (id INTEGER PRIMARY KEY, active INTEGER)")

    conn.execute("INSERT INTO users VALUES ('1', 'AAPL')")
    conn.execute("INSERT INTO users VALUES ('999', 'ORPHAN')")  # no matching portfolios row
    conn.execute("INSERT INTO portfolios (user_id, ticker) VALUES (1, 'AAPL')")
    conn.execute("INSERT INTO news_history (ticker, first_seen_at) VALUES ('AAPL', '2026-06-16T00:00:00')")
    conn.execute("INSERT INTO news_history (ticker, first_seen_at) VALUES ('AAPL', '2026-08-01T00:00:00')")
    conn.execute("INSERT INTO price_alerts (active) VALUES (0)")
    conn.execute("INSERT INTO price_alerts (active) VALUES (1)")
    conn.commit()
    conn.close()


def test_check_database_hygiene_finds_orphans_and_counts(tmp_path):
    db_path = str(tmp_path / "test.db")
    _build_test_db(db_path)

    result = maintenance.check_database_hygiene(db_path=db_path)

    assert result["table_counts"]["news_history"] == 2
    assert result["orphaned_legacy_users"] == ["999"]
    assert result["inactive_price_alerts"] == 1
    assert "prune_news_history_90d" in result["proposed_sql"]


def test_check_database_hygiene_missing_db(tmp_path):
    result = maintenance.check_database_hygiene(db_path=str(tmp_path / "nope.db"))
    assert "error" in result


# --- check_docs_drift ---

def test_check_docs_drift_finds_missing_command_and_casing(tmp_path):
    (tmp_path / "bot.py").write_text(textwrap.dedent("""
        SUPPORTED_COMMANDS = ["start", "peek", "recentnews"]
    """))
    (tmp_path / "README.md").write_text(textwrap.dedent("""
        | `peek TICKER` | Current price | |
        | `recentNews TICKER` | News | |
    """))
    result = maintenance.check_docs_drift(repo_root=str(tmp_path))

    assert "start" in result["missing_from_readme"]
    assert {"code": "recentnews", "readme": "recentNews"} in result["readme_casing_mismatches"]


def test_check_docs_drift_finds_stale_overview_function(tmp_path):
    (tmp_path / "bot.py").write_text("SUPPORTED_COMMANDS = []\n")
    (tmp_path / "README.md").write_text("")
    (tmp_path / "overview.md").write_text(textwrap.dedent("""
        ### `long_gone_function()`
        - Does: nothing anymore.
    """))
    result = maintenance.check_docs_drift(repo_root=str(tmp_path))
    assert "long_gone_function" in result["stale_overview_functions"]


def test_check_docs_drift_finds_orphaned_md_file(tmp_path):
    (tmp_path / "bot.py").write_text("SUPPORTED_COMMANDS = []\n")
    (tmp_path / "README.md").write_text("")
    (tmp_path / "overview.md").write_text("# Overview\nNo mention of the other file.\n")
    (tmp_path / "older.md").write_text("stale notes")
    result = maintenance.check_docs_drift(repo_root=str(tmp_path))
    assert "older.md" in result["orphaned_md_files"]


# --- check_dead_code ---

def test_check_dead_code_flags_unreferenced_function(tmp_path):
    (tmp_path / "scheduler.py").write_text(textwrap.dedent("""
        async def summary_dispatcher_job(context):
            pass

        async def unused_helper_job(context):
            pass
    """))
    (tmp_path / "bot.py").write_text(textwrap.dedent("""
        from scheduler import summary_dispatcher_job

        def main():
            summary_dispatcher_job(None)
    """))
    result = maintenance.check_dead_code(repo_root=str(tmp_path))
    candidates = {c["function"] for c in result["unreferenced_candidates"]}
    assert "unused_helper_job" in candidates
    assert "summary_dispatcher_job" not in candidates


def test_check_dead_code_excludes_acknowledged_functions(tmp_path):
    (tmp_path / "scheduler.py").write_text(textwrap.dedent("""
        async def morning_summary_job(context):
            pass
    """))
    result = maintenance.check_dead_code(repo_root=str(tmp_path))
    candidates = {c["function"] for c in result["unreferenced_candidates"]}
    assert "morning_summary_job" not in candidates


def test_check_dead_code_ignores_dispatch_style_calls(tmp_path):
    (tmp_path / "handlers.py").write_text(textwrap.dedent("""
        async def handle_peek(message, args):
            pass

        async def dispatch_action(command, args):
            if command == "peek":
                await handle_peek(None, args)
    """))
    result = maintenance.check_dead_code(repo_root=str(tmp_path))
    candidates = {c["function"] for c in result["unreferenced_candidates"]}
    assert "handle_peek" not in candidates


# --- check_secrets ---

@patch("maintenance._run")
def test_check_secrets_finds_tracked_file_match(mock_run, tmp_path):
    leaky = tmp_path / "leaky.py"
    leaky.write_text('TOKEN = "123456789:FAKEtoken00000000000000000000000000"\n')

    def side_effect(cmd, cwd=None, timeout=30):
        if cmd[0] == "git":
            return "leaky.py\n", 0
        return "", 0

    mock_run.side_effect = side_effect
    result = maintenance.check_secrets(repo_root=str(tmp_path))
    assert result["critical"] is True
    assert result["findings"][0]["pattern"] == "telegram_token"
    assert "FAKEtoken0000" not in str(result["findings"])


@patch("maintenance._run", return_value=("", 0))
def test_check_secrets_clean_repo(mock_run, tmp_path):
    result = maintenance.check_secrets(repo_root=str(tmp_path))
    assert result["critical"] is False
    assert result["findings"] == []


# --- build_report ---

@patch("maintenance.check_secrets", return_value={"critical": False, "findings": []})
@patch("maintenance.check_dead_code", return_value={"unreferenced_candidates": []})
@patch("maintenance.check_docs_drift", return_value={
    "missing_from_readme": [], "readme_casing_mismatches": [], "stale_overview_functions": [],
    "undocumented_functions": [], "stale_paths": [], "orphaned_md_files": [],
})
@patch("maintenance.check_database_hygiene", return_value={"table_counts": {"news_history": 5}, "orphaned_legacy_users": []})
@patch("maintenance.check_dependency_drift", return_value={"drifted": [], "undeclared_transitive": []})
@patch("maintenance.check_systemd_health", return_value={"active_state": "active", "error_line_count": 0})
@patch("maintenance.check_tests", return_value={"passed": True, "exit_code": 0, "summary": "", "duration_s": 1.0})
def test_build_report_quiet_when_everything_clean(*mocks):
    report = maintenance.build_report(repo_root="/tmp")
    assert report["quiet"] is True
    assert report["findings"] == []
    assert report["critical"] is False


@patch("maintenance.check_secrets", return_value={"critical": True, "findings": [{"location": "x", "pattern": "telegram_token", "masked": "1234…abcd"}]})
@patch("maintenance.check_dead_code", return_value={"unreferenced_candidates": []})
@patch("maintenance.check_docs_drift", return_value={
    "missing_from_readme": [], "readme_casing_mismatches": [], "stale_overview_functions": [],
    "undocumented_functions": [], "stale_paths": [], "orphaned_md_files": [],
})
@patch("maintenance.check_database_hygiene", return_value={"table_counts": {"news_history": 5}, "orphaned_legacy_users": []})
@patch("maintenance.check_dependency_drift", return_value={"drifted": [], "undeclared_transitive": []})
@patch("maintenance.check_systemd_health", return_value={"active_state": "active", "error_line_count": 0})
@patch("maintenance.check_tests", return_value={"passed": True, "exit_code": 0, "summary": "", "duration_s": 1.0})
def test_build_report_critical_on_secret_leak(*mocks):
    report = maintenance.build_report(repo_root="/tmp")
    assert report["quiet"] is False
    assert report["critical"] is True
    assert any(f["area"] == "secrets" for f in report["findings"])
