# Session Notes 2026-12-23

## Weight guidance

The draft check-in uses the elapsed days since the last completed workout of
the same routine. It suggests keeping weights on days 0–3 and 11–21, considering
a small increase on days 4–10 if the last sets felt comfortable, and considering
starting lighter from day 22. Day 3 uses the keep-weight guidance because it was
in both requested ranges. Day 21 uses the keep-weight guidance because the
lighter recommendation applies after day 21.

All 129 Python tests and four opt-in Chromium tests passed. Ruff lint and
format checks passed for the changed Python files.

## Hosted deployment

Applied the service and template changes from `f2c75ef` to the hosted source.
All 56 scoped tests passed against that release candidate. Retained the previous
image, source files, and a consistent SQLite backup. Verified headings and
descriptions at days 0, 3, 4, 10, 11, 20, 21, and 22 in the running container
using simulated gaps. Public health, login, and authentication checks passed.
SQLite integrity passed and workout records matched the pre-deployment backup.
