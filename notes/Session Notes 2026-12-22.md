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
