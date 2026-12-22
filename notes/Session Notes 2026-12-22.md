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
