# Session Notes — 2026-12-22

## Completed exercises move to the bottom

The active workout now shows unfinished exercises first. Checking the last
included set or using the exercise header check moves the collapsed card below
unfinished exercises. Reopening or adding a set restores the card to routine
order among the unfinished exercises. Only the draft template changes order.

Reproduced the previous behavior in Chromium before applying the fix. All 57
scoped tests passed, including four browser workflows covering completion,
reload, reopening, and history. A separate synthetic workout verified Row first
and Squat last at 320, 375, 1000, and 1440 px, multiple completed exercises, and
adding a Squat set. Ruff lint and formatting passed.

## Hosted deployment

Deployed the workout template from 4bbbdae on the existing hosted source after
all 57 scoped tests passed there. Retained a rollback image, the previous
template, and a consistent SQLite backup. Verified the installed template,
public health and login, authentication redirects, static assets, and database
integrity. The deployed app rendered a completed card last, restored it on
reopening, and kept history in routine order using an in-memory workout copy.
No live workouts were submitted. Workout records matched the backup.

## Weekly weight guidance

Adjusted the check-in for a typical schedule of one A and one B workout each
week. It suggests considering a small increase through day 13, maintaining on
days 14–30, and considering lighter weights from day 31. The comparison still
uses the last completed workout of the same routine. No weights change automatically.

All 12 local guidance tests and 55 hosted candidate tests passed, along with
Ruff and formatting. Deployed the service and template after backing up the
previous image, files, and database. Verified both headings and descriptions
in the running app using simulated gaps of 8, 13, 14, 30, and 31 days. Public
health and login checks passed. SQLite integrity passed and workout records
matched the backup.
