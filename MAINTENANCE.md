# Weekly Maintenance Runbook

This file is followed literally by a headless, unattended `claude -p` run
(triggered by `stock-bot-maintenance.timer`, see AGENTS.md's Internal Tools
section). There is no human present to answer a permission prompt or clarify
an ambiguous instruction — if a step below doesn't clearly apply, stop and
report rather than guessing. Follow these steps in order.

## 0. Preconditions

Run `git status --porcelain`. If it prints anything at all, stop immediately:
write `{"skipped": "dirty working tree"}` as this run's report (see step 7's
location) and take no other action. An unattended run must never guess what a
human's in-progress uncommitted changes mean.

## 1. Run the checks

Run `python maintenance.py report`. It writes `maintenance_reports/<date>.json`
and also prints the same JSON to stdout. Read it.

## 2. Quiet week?

If `quiet` is `true` **and** step 5 (ideas) below produces nothing worth
surfacing: do nothing further. No file changes, no commit, no message. A
report was already written in step 1 — that's the only output of a quiet
week. This is the literal implementation of "see what needs to be done, if
at all."

## 3. Critical finding?

If `critical` is `true` (currently: any `sections.secrets.findings`), this is
always a real secret-shaped string found in a tracked file or the journal.
Do not attempt any fix. Do not run any Tier 0/1 action this pass, even if
other findings look routine — a secret-leak week gets nothing else mixed
into it. Go straight to step 6 (send) with the secret finding at the top,
masked exactly as `maintenance.py` returned it (never re-derive or re-print
the original match).

## 4. Otherwise: apply Tier 0 (always, no git impact)

- If `sections.docs.stale_paths` is non-empty: fix those absolute paths in
  `AGENTS.md` directly (it's local/gitignored — no commit needed).
- If `sections.docs.stale_overview_functions` or `undocumented_functions` is
  non-empty: update `overview.md` to match current source (also
  local/gitignored — no commit needed).

## 5. Apply Tier 1 (auto-commit, scoped narrowly)

The **only** standing Tier 1 action is: if `sections.docs.missing_from_readme`
or `readme_casing_mismatches` is non-empty, fix README.md's command table to
match `bot.py`'s `SUPPORTED_COMMANDS`. (The other one-time Tier 1 item from
this system's bootstrap — tracking `.gitignore` — is already done; don't
look for it again.)

Do not invent new Tier 1 categories. Anything not on this exact list is
Tier 2 (propose only, step 6) no matter how safe it looks.

After editing README.md:
1. Run `python maintenance.py test` (or re-run `python maintenance.py report`).
2. If tests fail: `git checkout -- README.md` (revert just this file, nothing
   else) and instead list this as a Tier 2 proposal in step 6 — do not
   investigate the test failure further.
3. If tests pass: `git add README.md` (never `git add -A`) and
   `git commit -m "..."` with a message describing exactly what changed and
   why. No `Co-authored-by` trailer (repo convention — see AGENTS.md).

Never run `git push`. Never touch any file outside this exact scope.

## 6. Compile Tier 2 proposals

Everything else non-quiet — dependency drift, dead-code candidates not in
`maintenance.py`'s `ACKNOWLEDGED_DEAD_CODE`, `sections.database` findings
(orphaned rows, `news_history` growth), a broken `venv/bin/pip`, anything
not explicitly listed as Tier 0/1 above — goes into a human-readable summary
as a proposal. Include the exact command/SQL from the report verbatim so it's
copy-pasteable. Never execute any of it.

## 7. Ideas (bounded, deduped)

Read `maintenance_reports/ideas_log.json` (a JSON array of previously-sent
idea summaries; treat a missing file as `[]`). Skim the current
`README.md` Features list and `stock_utils.py`/`handlers.py` for gaps.
Propose **0–2** short (1–2 sentence) feature ideas, only if genuinely new —
don't repeat anything already in the log, and don't force an idea just to
have one. Append whatever you send this week to `ideas_log.json` (create it
if missing). This section is always informational — never implemented
automatically, same rule as Tier 2/3.

## 8. Send the report

Build one plain-text summary: critical findings first (masked, verbatim from
the report — never re-derive), then what Tier 0/1 actions were taken (if
any), then Tier 2 proposals, then ideas. Send it with:

```bash
python broadcast.py --owner --file <path to the summary you just wrote>
```

Only ever use the already-masked report content here — never raw journal
excerpts, never anything read directly from `.env`/`portfolios.db` outside
what `maintenance.py`'s checks already returned.

If step 2's quiet-and-no-ideas condition was met, skip this step entirely —
send nothing.

## 9. Never do these, ever, from this runbook

- `git push`
- `sudo` anything, `systemctl restart`/`stop` (`stock-bot.service` restart is
  passwordless for the host user, which means this scoping is the *only*
  thing stopping an unattended run from restarting the live bot — take it
  seriously)
- Any write to `.env`, `portfolios.db`, or `venv/`
- Any SQL `DELETE`/`UPDATE` against `portfolios.db` — `maintenance.py`'s `db`
  check is read-only by design; keep it that way from here too
- Inventing a new Tier 0/1 category not explicitly listed above
