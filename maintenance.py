"""Internal, read-only hygiene checks for stock-bot: tests, service health,
dependency drift, DB hygiene, docs drift, dead-code candidates, secret leaks.

Not a Telegram command and needs no .env secrets -- every check here reads
source/DB/journal, never the live Telegram/OpenAI APIs. Designed to be run by
hand (`python maintenance.py report`) or from the weekly MAINTENANCE.md
runbook. See MAINTENANCE.md for how findings here turn into actions.
"""

import argparse
import ast
import glob
import json
import os
import re
import sqlite3
import subprocess
import sys
import time
from datetime import datetime, timezone

TELEGRAM_TOKEN_RE = re.compile(r"\d{8,10}:[A-Za-z0-9_-]{35}")
OPENAI_KEY_RE = re.compile(r"sk-[A-Za-z0-9_-]{20,}")

REPO_ROOT = os.path.dirname(os.path.abspath(__file__))


def _mask(secret: str) -> str:
    if len(secret) <= 10:
        return "*" * len(secret)
    return f"{secret[:4]}…{secret[-4:]}"


def mask_secret_like(text: str) -> str:
    """Masks anything token-shaped. Used on every journal line and every
    secret-scan match before it's ever written to a report or printed --
    this session leaked a real bot token via unmasked httpx logging."""
    text = TELEGRAM_TOKEN_RE.sub(lambda m: _mask(m.group(0)), text)
    text = OPENAI_KEY_RE.sub(lambda m: _mask(m.group(0)), text)
    return text


def _run(cmd, cwd=None, timeout=30):
    try:
        proc = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout)
        return proc.stdout, proc.returncode
    except Exception:
        return "", -1


def _venv_site_packages(repo_root: str) -> str | None:
    matches = glob.glob(os.path.join(repo_root, "venv", "lib", "python3.*", "site-packages"))
    return matches[0] if matches else None


# --- tests ---

def check_tests(repo_root: str = REPO_ROOT) -> dict:
    import shutil

    pytest_bin = shutil.which("pytest") or "/usr/bin/pytest"
    env = os.environ.copy()
    site_packages = _venv_site_packages(repo_root)
    if site_packages:
        env["PYTHONPATH"] = site_packages

    start = time.monotonic()
    try:
        proc = subprocess.run(
            [pytest_bin, "tests", "-q", "--tb=short"],
            cwd=repo_root, env=env, capture_output=True, text=True, timeout=300,
        )
        output = (proc.stdout or "") + (proc.stderr or "")
        exit_code = proc.returncode
    except Exception as e:
        output = f"Failed to run pytest: {e}"
        exit_code = -1
    duration = round(time.monotonic() - start, 1)

    tail = "\n".join(output.strip().splitlines()[-15:])
    return {
        "passed": exit_code == 0,
        "exit_code": exit_code,
        "summary": tail,
        "duration_s": duration,
    }


# --- systemd / journal health ---

def check_systemd_health(unit: str = "stock-bot.service", journal_lines: int = 500) -> dict:
    show_out, _ = _run(["systemctl", "show", unit, "-p", "ActiveState,SubState,NRestarts"])
    props = dict(line.split("=", 1) for line in show_out.strip().splitlines() if "=" in line)

    journal_out, _ = _run(["journalctl", "-u", unit, "-n", str(journal_lines), "--no-pager"])
    error_lines = [l for l in journal_out.splitlines() if re.search(r"Traceback|ERROR|CRITICAL|Exception", l)]
    masked_samples = [mask_secret_like(l) for l in error_lines[:10]]

    return {
        "active_state": props.get("ActiveState"),
        "sub_state": props.get("SubState"),
        "restarts": int(props.get("NRestarts", "0") or 0),
        "error_line_count": len(error_lines),
        "sample_errors": masked_samples,
    }


# --- dependency drift ---

_REQ_LINE_RE = re.compile(r"^([A-Za-z0-9_.\-]+)(\[[^\]]+\])?\s*(==|>=|<=|~=)?\s*([\w.\-]*)\s*$")


def _parse_requirements(path: str) -> list[dict]:
    deps = []
    if not os.path.exists(path):
        return deps
    for line in open(path):
        line = line.strip()
        if not line or line.startswith("#") or line.startswith("-r"):
            continue
        m = _REQ_LINE_RE.match(line)
        if m:
            deps.append({
                "name": m.group(1),
                "operator": m.group(3),
                "pinned_version": m.group(4) or None,
                "raw": line,
            })
    return deps


def check_dependency_drift(repo_root: str = REPO_ROOT) -> dict:
    deps = _parse_requirements(os.path.join(repo_root, "requirements.txt"))
    deps += _parse_requirements(os.path.join(repo_root, "requirements-dev.txt"))

    venv_python = os.path.join(repo_root, "venv", "bin", "python")
    out, rc = _run([venv_python, "-m", "pip", "list", "--format=json"], timeout=30)
    installed = {}
    if rc == 0:
        try:
            installed = {p["name"].lower(): p["version"] for p in json.loads(out)}
        except Exception:
            installed = {}

    drifted = []
    declared_names = set()
    for dep in deps:
        declared_names.add(dep["name"].lower())
        inst_version = installed.get(dep["name"].lower())
        if inst_version and dep["operator"] in (None, ">=", "<=", "~="):
            drifted.append({
                "name": dep["name"],
                "declared": dep["raw"],
                "installed": inst_version,
                "severity": "warn" if dep["operator"] in (None, ">=") else "info",
            })

    ignore_modules = {"stock_utils", "database", "handlers", "scheduler", "bot", "ai_utils", "broadcast", "maintenance"}
    stdlib = getattr(sys, "stdlib_module_names", frozenset())
    undeclared = {}
    for pyfile in glob.glob(os.path.join(repo_root, "*.py")):
        try:
            src = open(pyfile).read()
        except Exception:
            continue
        for imp in re.findall(r"^\s*(?:import|from)\s+([a-zA-Z0-9_]+)", src, re.MULTILINE):
            if imp in ignore_modules or imp in stdlib:
                continue
            if imp.lower() in installed and imp.lower() not in declared_names:
                undeclared[imp] = installed[imp.lower()]

    return {
        "drifted": drifted,
        "undeclared_transitive": [{"module": k, "installed": v} for k, v in sorted(undeclared.items())],
    }


# --- database hygiene ---

def check_database_hygiene(db_path: str | None = None, repo_root: str = REPO_ROOT) -> dict:
    db_path = db_path or os.path.join(repo_root, "portfolios.db")
    if not os.path.exists(db_path):
        return {"error": f"{db_path} not found"}

    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    try:
        table_counts = {}
        for table in ("users", "portfolios", "news_cache", "user_settings", "news_history", "price_alerts"):
            try:
                table_counts[table] = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            except sqlite3.OperationalError:
                table_counts[table] = None

        oldest = newest = None
        if table_counts.get("news_history"):
            oldest, newest = conn.execute(
                "SELECT MIN(first_seen_at), MAX(first_seen_at) FROM news_history"
            ).fetchone()

        orphaned_legacy_users = []
        try:
            rows = conn.execute(
                """
                SELECT chat_id FROM users
                WHERE CAST(chat_id AS INTEGER) NOT IN (SELECT DISTINCT user_id FROM portfolios)
                """
            ).fetchall()
            orphaned_legacy_users = [r[0] for r in rows]
        except sqlite3.OperationalError:
            pass

        inactive_price_alerts = table_counts.get("price_alerts")
        if inactive_price_alerts is not None:
            inactive_price_alerts = conn.execute(
                "SELECT COUNT(*) FROM price_alerts WHERE active = 0"
            ).fetchone()[0]

        return {
            "table_counts": table_counts,
            "news_history_oldest": oldest,
            "news_history_newest": newest,
            "orphaned_legacy_users": orphaned_legacy_users,
            "inactive_price_alerts": inactive_price_alerts,
            "proposed_sql": {
                "prune_news_history_90d": "DELETE FROM news_history WHERE first_seen_at < date('now','-90 days');",
                "remove_orphaned_legacy_users": (
                    "DELETE FROM users WHERE chat_id NOT IN "
                    "(SELECT DISTINCT CAST(user_id AS TEXT) FROM portfolios);"
                ),
                "clear_inactive_price_alerts": "DELETE FROM price_alerts WHERE active = 0;",
            },
        }
    finally:
        conn.close()


# --- docs drift ---

def _extract_supported_commands(bot_py_path: str) -> list[str]:
    if not os.path.exists(bot_py_path):
        return []
    tree = ast.parse(open(bot_py_path).read())
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id == "SUPPORTED_COMMANDS" for t in node.targets
        ):
            if isinstance(node.value, ast.List):
                return [elt.value for elt in node.value.elts if isinstance(elt, ast.Constant)]
    return []


def _extract_readme_commands(readme_path: str) -> set[str]:
    if not os.path.exists(readme_path):
        return set()
    text = open(readme_path).read()
    return {m.group(1) for m in re.finditer(r"^\|\s*`(\w+)", text, re.MULTILINE)}


def _extract_overview_functions(overview_path: str) -> set[str]:
    if not os.path.exists(overview_path):
        return set()
    text = open(overview_path).read()
    return {m.group(1) for m in re.finditer(r"^###\s+`([a-zA-Z_][a-zA-Z0-9_]*)\(", text, re.MULTILINE)}


def _extract_source_functions(repo_root: str) -> set[str]:
    funcs = set()
    for pyfile in glob.glob(os.path.join(repo_root, "*.py")):
        try:
            tree = ast.parse(open(pyfile).read())
        except SyntaxError:
            continue
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                funcs.add(node.name)
    return funcs


def check_docs_drift(repo_root: str = REPO_ROOT) -> dict:
    bot_py = os.path.join(repo_root, "bot.py")
    readme = os.path.join(repo_root, "README.md")
    overview = os.path.join(repo_root, "overview.md")
    agents = os.path.join(repo_root, "AGENTS.md")

    supported_exact = _extract_supported_commands(bot_py)
    supported_lower = {c.lower() for c in supported_exact}
    readme_cmds_exact = _extract_readme_commands(readme)
    readme_cmds_lower = {c.lower() for c in readme_cmds_exact}

    missing_from_readme = sorted(supported_lower - readme_cmds_lower)

    casing_mismatches = []
    for cmd in supported_exact:
        for r in readme_cmds_exact:
            if r.lower() == cmd.lower() and r != cmd:
                casing_mismatches.append({"code": cmd, "readme": r})

    stale_overview_functions = []
    undocumented_functions = []
    if os.path.exists(overview):
        overview_funcs = _extract_overview_functions(overview)
        source_funcs = _extract_source_functions(repo_root)
        stale_overview_functions = sorted(overview_funcs - source_funcs)
        public_source_funcs = {f for f in source_funcs if not f.startswith("_") and f != "main"}
        undocumented_functions = sorted(public_source_funcs - overview_funcs)

    stale_paths = []
    for doc_path in (agents, overview):
        if not os.path.exists(doc_path):
            continue
        text = open(doc_path).read()
        for raw_path in set(re.findall(r"/home/[\w./\-]+", text)):
            clean = raw_path.rstrip(".,:;'\")")
            if not os.path.exists(clean):
                stale_paths.append({"doc": os.path.basename(doc_path), "path": clean})

    orphaned_md_files = []
    if os.path.exists(overview):
        overview_text = open(overview).read()
        for md_file in glob.glob(os.path.join(repo_root, "*.md")):
            name = os.path.basename(md_file)
            if name not in ("README.md", "overview.md", "AGENTS.md") and name not in overview_text:
                orphaned_md_files.append(name)

    return {
        "missing_from_readme": missing_from_readme,
        "readme_casing_mismatches": casing_mismatches,
        "stale_overview_functions": stale_overview_functions,
        "undocumented_functions": undocumented_functions,
        "stale_paths": stale_paths,
        "orphaned_md_files": sorted(orphaned_md_files),
    }


# --- dead code heuristic ---

# Reviewed and deliberately kept despite having no production call site, so
# they shouldn't keep resurfacing as a weekly finding. Re-review periodically
# rather than deleting this list wholesale.
ACKNOWLEDGED_DEAD_CODE = {
    "morning_summary_job": "kept as a manual/batch summary utility (see AGENTS.md)",
    "get_recent_news_history": "kept as a future/manual lookup utility",
}


def check_dead_code(repo_root: str = REPO_ROOT) -> dict:
    root_files = [
        f for f in glob.glob(os.path.join(repo_root, "*.py"))
        if os.path.basename(f) != "maintenance.py"
    ]

    module_defs = {}
    sources = {}
    for f in root_files:
        try:
            src = open(f).read()
            tree = ast.parse(src)
        except SyntaxError:
            continue
        sources[f] = src
        module_defs[f] = {
            node.name for node in tree.body
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        }

    exclude = {"main"}
    candidates = []
    for f, names in module_defs.items():
        for name in names:
            if name in exclude or name.startswith("_") or name in ACKNOWLEDGED_DEAD_CODE:
                continue
            pattern = re.compile(r"\b" + re.escape(name) + r"\b")
            ref_count = 0
            for other_f, src in sources.items():
                occurrences = len(pattern.findall(src))
                if other_f == f:
                    occurrences -= 1  # exclude its own def line
                ref_count += max(occurrences, 0)
            if ref_count == 0:
                candidates.append({"function": name, "module": os.path.basename(f)})

    return {"unreferenced_candidates": sorted(candidates, key=lambda c: c["function"])}


# --- secret leak scan ---

# This file's own tests deliberately contain synthetic, token-shaped strings
# to verify masking/detection -- excluded here or every run would self-flag.
SECRET_SCAN_EXCLUDE = {"tests/test_maintenance.py"}


def check_secrets(repo_root: str = REPO_ROOT, journal_unit: str = "stock-bot.service", journal_lines: int = 500) -> dict:
    findings = []

    out, rc = _run(["git", "ls-files"], cwd=repo_root, timeout=15)
    if rc == 0:
        for rel_path in out.splitlines():
            if rel_path in SECRET_SCAN_EXCLUDE:
                continue
            full = os.path.join(repo_root, rel_path)
            if not os.path.isfile(full):
                continue
            try:
                text = open(full, errors="ignore").read()
            except Exception:
                continue
            for pattern_name, pattern in (("telegram_token", TELEGRAM_TOKEN_RE), ("openai_key", OPENAI_KEY_RE)):
                for m in pattern.finditer(text):
                    findings.append({"location": rel_path, "pattern": pattern_name, "masked": _mask(m.group(0))})

    journal_out, _ = _run(["journalctl", "-u", journal_unit, "-n", str(journal_lines), "--no-pager"])
    for pattern_name, pattern in (("telegram_token", TELEGRAM_TOKEN_RE), ("openai_key", OPENAI_KEY_RE)):
        for m in pattern.finditer(journal_out):
            findings.append({"location": "journal", "pattern": pattern_name, "masked": _mask(m.group(0))})

    return {"critical": len(findings) > 0, "findings": findings}


# --- report ---

def build_report(repo_root: str = REPO_ROOT) -> dict:
    sections = {
        "tests": check_tests(repo_root),
        "systemd": check_systemd_health(),
        "dependencies": check_dependency_drift(repo_root),
        "database": check_database_hygiene(repo_root=repo_root),
        "docs": check_docs_drift(repo_root),
        "dead_code": check_dead_code(repo_root),
        "secrets": check_secrets(repo_root),
    }

    findings = []
    if not sections["tests"]["passed"]:
        findings.append({"severity": "critical", "area": "tests", "detail": "Test suite is failing."})
    if sections["secrets"]["critical"]:
        findings.append({
            "severity": "critical", "area": "secrets",
            "detail": f"{len(sections['secrets']['findings'])} secret-shaped string(s) found.",
        })
    if sections["systemd"].get("error_line_count"):
        findings.append({
            "severity": "warn", "area": "systemd",
            "detail": f"{sections['systemd']['error_line_count']} error-looking journal line(s) recently.",
        })
    if sections["dependencies"]["drifted"] or sections["dependencies"]["undeclared_transitive"]:
        findings.append({"severity": "info", "area": "dependencies", "detail": "Dependency drift detected."})
    docs = sections["docs"]
    if any(docs.get(k) for k in (
        "missing_from_readme", "readme_casing_mismatches", "stale_overview_functions",
        "stale_paths", "orphaned_md_files",
    )):
        findings.append({"severity": "info", "area": "docs", "detail": "Documentation drift detected."})
    if sections["dead_code"]["unreferenced_candidates"]:
        findings.append({
            "severity": "info", "area": "dead_code",
            "detail": f"{len(sections['dead_code']['unreferenced_candidates'])} unreferenced function candidate(s).",
        })
    db = sections["database"]
    news_history_count = (db.get("table_counts") or {}).get("news_history") or 0
    if db.get("orphaned_legacy_users") or news_history_count > 1000:
        findings.append({"severity": "info", "area": "database", "detail": "Database hygiene items to review."})

    critical = any(f["severity"] == "critical" for f in findings)
    quiet = len(findings) == 0

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "sections": sections,
        "findings": findings,
        "quiet": quiet,
        "critical": critical,
    }


def main():
    parser = argparse.ArgumentParser(description="Read-only hygiene checks for stock-bot.")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("test")
    sub.add_parser("journal")
    sub.add_parser("deps")
    sub.add_parser("db")
    sub.add_parser("docs")
    sub.add_parser("deadcode")
    sub.add_parser("secrets")
    report_parser = sub.add_parser("report")
    report_parser.add_argument("--out", help="Path to write the JSON report to (default: maintenance_reports/<date>.json)")

    args = parser.parse_args()

    dispatch = {
        "test": check_tests,
        "journal": check_systemd_health,
        "deps": check_dependency_drift,
        "db": check_database_hygiene,
        "docs": check_docs_drift,
        "deadcode": check_dead_code,
        "secrets": check_secrets,
    }

    if args.command in dispatch:
        result = dispatch[args.command]() if args.command != "journal" else dispatch[args.command]()
        print(json.dumps(result, indent=2, default=str))
        sys.exit(0)

    if args.command == "report":
        report = build_report()
        out_path = args.out
        if not out_path:
            reports_dir = os.path.join(REPO_ROOT, "maintenance_reports")
            os.makedirs(reports_dir, exist_ok=True)
            date_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
            out_path = os.path.join(reports_dir, f"{date_str}.json")
        with open(out_path, "w") as f:
            json.dump(report, f, indent=2, default=str)
        print(json.dumps(report, indent=2, default=str))
        sys.exit(2 if report["critical"] else (1 if not report["quiet"] else 0))


if __name__ == "__main__":
    main()
