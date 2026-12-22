import os
import socket
import threading
import time
from datetime import datetime, timedelta

import pytest
import uvicorn
from playwright.sync_api import expect, sync_playwright

from gym_workouts.app import create_app
from gym_workouts.contracts import parse_note


@pytest.mark.skipif(
    os.environ.get("GYM_BROWSER_TESTS") != "1", reason="Opt-in browser verification"
)
@pytest.mark.parametrize("settle_delay", [20, 200])
def test_workout_and_rest_timers(configured, settle_delay):
    settings, _factory, _service = configured
    app = create_app(settings)
    app.state.service.today = lambda: "2026-10-11"
    server = uvicorn.Server(uvicorn.Config(app, log_level="error"))
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        sock.listen(128)
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        deadline = time.monotonic() + 10
        while not server.started and time.monotonic() < deadline:
            time.sleep(0.02)
        assert server.started
        try:
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(
                    executable_path=os.environ.get("GYM_CHROMIUM_PATH") or None
                )
                page = browser.new_page(viewport={"width": 1440, "height": 1000})
                page.route("https://www.youtube-nocookie.com/**", lambda route: route.abort())
                errors = []
                page.on("pageerror", lambda error: errors.append(str(error)))
                page.goto(f"http://127.0.0.1:{sock.getsockname()[1]}")
                expect(page.get_by_role("region", name="Workout timers")).to_have_count(0)
                page.evaluate("delay => htmx.config.defaultSettleDelay = delay", settle_delay)
                page.get_by_role("button", name="Start workout", exact=False).click()
                panel = page.get_by_role("region", name="Workout timers")
                expect(panel).to_be_visible()
                expect(page.locator("#workout.htmx-settling")).to_have_count(0)
                session_id = panel.get_attribute("data-session-id")
                started_at = datetime.fromisoformat(panel.get_attribute("data-started-at"))
                page.clock.install(time=started_at)
                page.clock.pause_at(started_at + timedelta(seconds=10))
                expect(page.locator("#workout-clock")).to_have_text("00:10")
                revision = page.locator("#revision").input_value()
                page.get_by_label("Rest duration").select_option("60")
                expect(page.locator("#rest-clock")).to_have_text("01:00")
                page.get_by_role("button", name="Start rest", exact=True).click()
                page.clock.fast_forward(20_000)
                expect(page.locator("#rest-clock")).to_have_text("00:40")
                expect(page.locator("#workout-clock")).to_have_text("00:30")
                expect(page.locator("#revision")).to_have_value(revision)
                set_check = page.get_by_role("button", name="Bench Press set 1 complete")
                set_check.click()
                expect(set_check).to_have_attribute("aria-pressed", "true")
                page.clock.run_for(settle_delay + 100)
                expect(page.locator("#rest-clock")).to_have_text("01:00")
                expect(page.locator("#rest-status")).to_have_text("Resting…")
                page.clock.fast_forward(20_000)
                page.reload()
                expect(page.locator("#rest-clock")).to_have_text("00:40")
                expect(page.locator("#workout-clock")).to_have_text("00:50")
                page.evaluate("delay => htmx.config.defaultSettleDelay = delay", settle_delay)
                set_check.click()
                expect(set_check).to_have_attribute("aria-pressed", "false")
                page.clock.run_for(settle_delay + 100)
                expect(page.locator("#rest-clock")).to_have_text("00:40")
                # A rejected completion leaves the current rest running.
                page.locator("#revision").evaluate("input => input.value = '0'")
                set_check.click()
                expect(page.locator("#save-status")).to_contain_text("A newer edit exists.")
                expect(set_check).to_have_attribute("aria-pressed", "false")
                expect(page.locator("#rest-clock")).to_have_text("00:40")
                page.reload()
                page.evaluate("delay => htmx.config.defaultSettleDelay = delay", settle_delay)
                # A structural HTMX replacement must preserve both clocks.
                page.get_by_role("button", name="Add set to Bench Press", exact=True).click()
                expect(
                    page.get_by_role("spinbutton", name="Bench Press set 3 reps", exact=True)
                ).to_be_visible()
                page.clock.run_for(settle_delay + 100)
                expect(page.locator("#workout.htmx-settling")).to_have_count(0)
                expect(page.locator("#rest-clock")).to_have_text("00:40")
                page.clock.fast_forward(45_000)
                expect(page.locator("#rest-clock")).to_have_text("00:00")
                expect(page.locator("#rest-status")).to_have_text("Rest finished.")
                page.get_by_role("button", name="Restart rest", exact=True).click()
                expect(page.locator("#rest-clock")).to_have_text("01:00")
                page.clock.fast_forward(5_000)
                page.get_by_role("button", name="Clear", exact=True).click()
                expect(page.locator("#rest-clock")).to_have_text("01:00")
                expect(page.locator("#rest-status")).to_have_text("Starts when you check a set.")
                # Duration changes clear an active rest; hours do not wrap to zero.
                page.get_by_role("button", name="Start rest", exact=True).click()
                page.get_by_label("Rest duration").select_option("120")
                expect(page.locator("#rest-clock")).to_have_text("02:00")
                expect(page.get_by_role("button", name="Start rest", exact=True)).to_be_visible()
                page.clock.fast_forward(3_600_000)
                expect(page.locator("#workout-clock")).to_have_text("01:01:40")
                for width in (1440, 375, 320):
                    page.set_viewport_size({"width": width, "height": 900})
                    page.locator("#notes").scroll_into_view_if_needed()
                    expect(panel).to_be_in_viewport()
                    assert page.evaluate(
                        "document.documentElement.scrollWidth <= window.innerWidth"
                    )
                page.get_by_role("button", name="Start rest", exact=True).click()
                page.get_by_role("button", name="Finish workout", exact=False).click()
                page.wait_for_url(f"http://127.0.0.1:{sock.getsockname()[1]}/")
                expect(panel).to_have_count(0)
                assert (
                    page.evaluate("id => localStorage.getItem(`gym-rest:${id}`)", session_id)
                    is None
                )
                page.goto(f"http://127.0.0.1:{sock.getsockname()[1]}/workouts/{session_id}")
                expect(panel).to_have_count(0)
                # A different workout starts fresh, even with browser storage blocked.
                page.clock.resume()
                page.goto(f"http://127.0.0.1:{sock.getsockname()[1]}/")
                page.get_by_role("button", name="Start workout", exact=False).click()
                expect(panel).to_be_visible()
                expect(page.locator("#rest-clock")).to_have_text("01:30")
                page.add_init_script(
                    """for (const method of ['getItem', 'setItem', 'removeItem']) {
                      Storage.prototype[method] = () => { throw new Error('Storage blocked'); };
                    }"""
                )
                page.reload()
                page.clock.pause_at(
                    datetime.fromisoformat(panel.get_attribute("data-started-at"))
                    + timedelta(hours=2)
                )
                page.get_by_role("button", name="Row set 1 complete", exact=True).click()
                row_card = page.get_by_role("region", name="Row", exact=True)
                expect(row_card.locator(".exercise-status")).to_have_text("Completed")
                page.clock.run_for(100)
                expect(page.locator("#workout.htmx-settling")).to_have_count(0)
                page.clock.fast_forward(5_000)
                expect(page.locator("#rest-clock")).to_have_text("01:25")
                page.once("dialog", lambda dialog: dialog.accept())
                page.get_by_role("button", name="Cancel workout", exact=True).click()
                expect(
                    page.get_by_role("button", name="Start workout", exact=False)
                ).to_be_visible()
                expect(panel).to_have_count(0)
                assert errors == []
                browser.close()
        finally:
            server.should_exit = True
            thread.join(timeout=10)


@pytest.mark.skipif(
    os.environ.get("GYM_BROWSER_TESTS") != "1", reason="Opt-in browser verification"
)
@pytest.mark.parametrize("settle_delay", [20, 200])
@pytest.mark.parametrize("configured", [4], indirect=True)
def test_desktop_recording_autosave_removal_and_finish(configured, settle_delay):
    settings, _factory, _service = configured
    app = create_app(settings)
    app.state.service.today = lambda: "2026-10-11"
    server = uvicorn.Server(uvicorn.Config(app, log_level="error"))
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        sock.listen(128)
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        deadline = time.monotonic() + 10
        while not server.started and time.monotonic() < deadline:
            time.sleep(0.02)
        assert server.started
        try:
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(
                    executable_path=os.environ.get("GYM_CHROMIUM_PATH") or None
                )
                page = browser.new_page(viewport={"width": 1440, "height": 1000})
                page.route("https://www.youtube-nocookie.com/**", lambda route: route.abort())
                errors = []
                page.on("pageerror", lambda error: errors.append(str(error)))
                page.goto(f"http://127.0.0.1:{sock.getsockname()[1]}")
                page.evaluate("delay => htmx.config.defaultSettleDelay = delay", settle_delay)
                expect(page.get_by_role("heading", name="Workout B", exact=True)).to_be_visible()
                preview = page.locator("[data-routine-preview]:visible")
                expect(preview.locator("li")).to_have_text(
                    [
                        "Deadlift",
                        "Bench Press",
                        "Front Raise",
                        "Leg Raise",
                        "Left Oblique Raise",
                        "Right Oblique Raise",
                        "Physical Therapy",
                    ]
                )
                for width in (1440, 375, 320):
                    page.set_viewport_size({"width": width, "height": 1000})
                    page.get_by_label("Today’s routine").select_option("A")
                    expect(
                        page.get_by_role("heading", name="Workout A", exact=True)
                    ).to_be_visible()
                    expect(preview.locator("li")).to_have_text(
                        [
                            "Squat",
                            "Row",
                            "Leg Raise",
                            "Left Oblique Raise",
                            "Right Oblique Raise",
                            "Physical Therapy",
                        ]
                    )
                    assert page.evaluate(
                        "document.documentElement.scrollWidth <= window.innerWidth"
                    )
                    page.get_by_label("Today’s routine").select_option("B")
                    expect(preview.get_by_text("Deadlift", exact=True)).to_be_visible()
                assert app.state.service.state()["session"] is None
                page.set_viewport_size({"width": 1440, "height": 1000})
                page.get_by_role("button", name="Start workout", exact=False).click()
                field = page.get_by_role("spinbutton", name="Deadlift set 1 weight in lb")
                expect(field).to_have_value("47.5")
                expect(page.locator(".weight-guidance")).to_contain_text(
                    "Consider a small increase"
                )
                expect(page.locator(".guidance-history")).to_contain_text("2 days ago")
                # Swapped fields appear before HTMX attaches their form's event listeners.
                expect(page.locator("#workout.htmx-settling")).to_have_count(0)
                # Native LB controls move 2.5 pounds while typed decimals remain valid.
                field.fill("45")
                bounds = field.bounding_box()
                field.click(position={"x": bounds["width"] - 10, "y": bounds["height"] * 0.6})
                expect(field).to_have_value("42.5")
                field.click(position={"x": bounds["width"] - 10, "y": bounds["height"] * 0.4})
                expect(field).to_have_value("45")
                field.press("ArrowUp")
                expect(field).to_have_value("47.5")
                field.press("ArrowDown")
                expect(field).to_have_value("45")
                field.fill("45.125")
                field.press("ArrowDown")
                expect(field).to_have_value("42.625")
                assert field.evaluate("input => input.validity.valid")
                field.fill("0")
                field.press("ArrowDown")
                expect(field).to_have_value("0")
                field.fill("1.25")
                field.press("ArrowDown")
                expect(field).to_have_value("0")
                field.fill("")
                field.press("ArrowUp")
                expect(field).to_have_value("2.5")
                field.fill("99999998.5")
                field.press("ArrowUp")
                expect(field).to_have_value("99999999")
                expect(page.locator("#save-status")).to_have_text("Draft saved")
                revision = int(page.locator("#revision").input_value())
                field.fill("42.125")
                expect(page.locator("#revision")).to_have_value(str(revision + 1))
                completed_id = page.locator("#session-form").get_attribute("action").split("/")[2]
                home_url = f"http://127.0.0.1:{sock.getsockname()[1]}/"
                page.goto(f"{home_url}workouts/{completed_id}")
                page.evaluate("delay => htmx.config.defaultSettleDelay = delay", settle_delay)
                expect(
                    page.get_by_role("spinbutton", name="Deadlift set 1 weight in lb")
                ).to_have_value("42.125")
                # Minimizing is presentation only; keep it through form replacements.
                minimize = page.get_by_role("button", name="Minimize Deadlift", exact=True)
                minimize.focus()
                minimize.press("Enter")
                expand = page.get_by_role("button", name="Expand Deadlift", exact=True)
                expect(expand).to_have_attribute("aria-expanded", "false")
                expect(
                    page.locator('input[aria-label="Deadlift set 1 weight in lb"]')
                ).not_to_be_visible()
                for width in (375, 320):
                    page.set_viewport_size({"width": width, "height": 900})
                    assert page.evaluate(
                        "document.documentElement.scrollWidth <= window.innerWidth"
                    )
                    expect(expand).to_be_visible()
                page.set_viewport_size({"width": 1440, "height": 1000})
                page.get_by_role("button", name="Remove Leg Raise", exact=True).click()
                expect(
                    page.get_by_role("button", name="Restore Leg Raise", exact=True)
                ).to_be_visible()
                expect(page.locator("#workout.htmx-settling")).to_have_count(0)
                leg_card = page.get_by_role("region", name="Leg Raise", exact=True)
                expect(leg_card.locator(".exercise-body")).not_to_be_visible()
                expect(
                    page.get_by_role("button", name="Expand Leg Raise", exact=True)
                ).to_be_visible()
                expect(expand).to_have_attribute("aria-expanded", "false")
                page.reload()
                page.evaluate("delay => htmx.config.defaultSettleDelay = delay", settle_delay)
                expect(leg_card.locator(".exercise-body")).not_to_be_visible()
                expect(
                    page.get_by_role("button", name="Restore Leg Raise", exact=True)
                ).to_be_visible()
                # A normal minimized card resets after reload; removed cards remain collapsed.
                page.get_by_role("button", name="Minimize Deadlift", exact=True).click()
                page.get_by_role("button", name="Restore Leg Raise", exact=True).click()
                expect(
                    page.get_by_role("button", name="Remove Leg Raise", exact=True)
                ).to_be_visible()
                expect(page.locator("#workout.htmx-settling")).to_have_count(0)
                expect(leg_card.locator(".exercise-body")).to_be_visible()
                expect(page.locator(".weight-guidance")).to_contain_text(
                    "Consider a small increase"
                )
                expand.focus()
                expand.press("Space")
                expect(minimize).to_have_attribute("aria-expanded", "true")
                expect(
                    page.get_by_role("spinbutton", name="Deadlift set 1 weight in lb")
                ).to_have_value("42.125")
                expect(page.get_by_text("STATUS", exact=True)).to_have_count(0)
                expect(page.locator("select.set-state")).to_have_count(0)
                expect(page.locator(".exercise-icon svg")).to_have_count(7)
                set_check = page.get_by_role(
                    "button", name="Bench Press set 4 complete", exact=True
                )
                expect(set_check).to_have_attribute("aria-pressed", "false")
                fourth_reps = page.get_by_role("spinbutton", name="Bench Press set 4 reps")
                fourth_reps.fill("6")
                set_check.press("Space")
                expect(set_check).to_have_attribute("aria-pressed", "true")
                expect(page.locator("#workout.htmx-settling")).to_have_count(0)
                fourth_result = page.get_by_text("40 lb · 6 reps", exact=True)
                expect(fourth_result).to_be_visible()
                expect(fourth_reps).to_have_count(0)
                other_check = page.get_by_role(
                    "button", name="Bench Press set 3 complete", exact=True
                )
                expect(other_check).to_have_attribute("aria-pressed", "false")
                page.reload()
                page.evaluate("delay => htmx.config.defaultSettleDelay = delay", settle_delay)
                expect(set_check).to_have_attribute("aria-pressed", "true")
                expect(fourth_result).to_be_visible()
                fourth_set = page.get_by_role("button", name="Remove Bench Press set 4", exact=True)
                fourth_set.click()
                undo = page.get_by_role("button", name="Restore Bench Press set 4", exact=True)
                expect(undo).to_be_visible()
                expect(set_check).to_have_count(0)
                expect(
                    page.get_by_role("spinbutton", name="Bench Press set 3 weight in lb")
                ).to_be_visible()
                page.reload()
                page.evaluate("delay => htmx.config.defaultSettleDelay = delay", settle_delay)
                expect(undo).to_be_visible()
                undo.click()
                expect(fourth_set).to_be_visible()
                expect(fourth_result).to_be_visible()
                expect(page.locator("#workout.htmx-settling")).to_have_count(0)
                expect(set_check).to_have_attribute("aria-pressed", "true")
                set_check.click()
                expect(set_check).to_have_attribute("aria-pressed", "false")
                expect(page.locator("#workout.htmx-settling")).to_have_count(0)
                expect(fourth_reps).to_have_value("6")
                expect(
                    page.get_by_role("spinbutton", name="Bench Press set 4 weight in lb")
                ).to_have_value("40")
                fourth_set.click()
                expect(undo).to_be_visible()
                expect(page.locator("#workout.htmx-settling")).to_have_count(0)
                expect(page.locator("#progress-summary")).to_have_text(
                    "9 sets & activities included"
                )
                page.get_by_role("button", name="Add set to Bench Press", exact=True).click()
                fifth = page.get_by_role("spinbutton", name="Bench Press set 5 weight in lb")
                expect(fifth).to_have_value("40")
                expect(page.locator("#workout.htmx-settling")).to_have_count(0)
                revision = int(page.locator("#revision").input_value())
                fifth.fill("35")
                expect(page.locator("#revision")).to_have_value(str(revision + 1))
                # Complete saves the latest edit and only the included rows in this card.
                fifth.fill("35.125")
                check = page.get_by_role("button", name="Mark Bench Press complete", exact=True)
                check.focus()
                check.press("Enter")
                bench_card = page.get_by_role("region", name="Bench Press", exact=True)
                expect(bench_card.locator(".exercise-body")).not_to_be_visible()
                expect(bench_card.locator(".exercise-status")).to_have_text("Completed")
                titles = page.locator(".exercise-card h2")
                expect(titles.last).to_have_text("Bench Press")
                expect(
                    page.get_by_role("button", name="Completed Bench Press", exact=True)
                ).to_be_disabled()
                expect(page.locator("#workout.htmx-settling")).to_have_count(0)
                saved = app.state.service.get(completed_id)
                bench_rows = [row for row in saved["sets"] if row["name"] == "bench press"]
                assert [row["state"] for row in bench_rows] == ["performed"] * 3 + [
                    "removed",
                    "performed",
                ]
                assert bench_rows[-1]["weight"] == "35.125"
                assert saved["status"] == "draft"
                for width in (1440, 375, 320):
                    page.set_viewport_size({"width": width, "height": 1000})
                    expect(bench_card.locator(".exercise-status")).to_be_visible()
                    assert page.evaluate(
                        "document.documentElement.scrollWidth <= window.innerWidth"
                    )
                page.set_viewport_size({"width": 1440, "height": 1000})
                page.get_by_role("button", name="Expand Bench Press", exact=True).click()
                fifth_result = bench_card.get_by_text("35.125 lb · 5 reps", exact=True)
                expect(fifth_result).to_be_visible()
                areas = page.get_by_role("textbox", name="Physical Therapy area 1", exact=True)
                revision = int(page.locator("#revision").input_value())
                areas.fill("Ankle")
                expect(page.locator("#revision")).to_have_value(str(revision + 1))
                page.get_by_role("button", name="Add area to Physical Therapy", exact=True).click()
                second_area = page.get_by_role(
                    "textbox", name="Physical Therapy area 2", exact=True
                )
                expect(second_area).to_be_visible()
                expect(page.locator("#workout.htmx-settling")).to_have_count(0)
                # An explicitly expanded completed card stays open through other actions.
                expect(fifth_result).to_be_visible()
                revision = int(page.locator("#revision").input_value())
                second_area.fill("Elbow")
                expect(page.locator("#revision")).to_have_value(str(revision + 1))
                page.get_by_role(
                    "button", name="Remove Physical Therapy area 1", exact=True
                ).click()
                restore_area = page.get_by_role(
                    "button", name="Restore Physical Therapy area 1", exact=True
                )
                expect(restore_area).to_be_visible()
                expect(second_area).to_have_value("Elbow")
                page.reload()
                page.evaluate("delay => htmx.config.defaultSettleDelay = delay", settle_delay)
                expect(bench_card.locator(".exercise-body")).not_to_be_visible()
                expect(bench_card.locator(".exercise-status")).to_have_text("Completed")
                expect(titles.last).to_have_text("Bench Press")
                page.get_by_role("button", name="Expand Bench Press", exact=True).click()
                expect(restore_area).to_be_visible()
                restore_area.click()
                expect(areas).to_have_value("Ankle")
                expect(fifth_result).to_be_visible()
                expect(page.locator("#workout.htmx-settling")).to_have_count(0)
                # Therapy uses the same completion action and saves a pending label edit.
                second_area.fill("Wrist")
                page.get_by_role(
                    "button", name="Mark Physical Therapy complete", exact=True
                ).click()
                therapy_card = page.get_by_role("region", name="Physical Therapy", exact=True)
                expect(therapy_card.locator(".exercise-body")).not_to_be_visible()
                expect(therapy_card.locator(".exercise-status")).to_have_text("Completed")
                expect(page.locator("#workout.htmx-settling")).to_have_count(0)
                assert app.state.service.get(completed_id)["therapy_areas"] == "Ankle, Wrist"
                # Finish must submit the current input even before a delayed autosave runs.
                field = page.get_by_role("spinbutton", name="Deadlift set 1 weight in lb")
                field.fill("40.125")
                page.get_by_role("button", name="Minimize Deadlift", exact=True).click()
                finish_dialogs = []

                def record_finish_dialog(dialog):
                    finish_dialogs.append(dialog.type)
                    dialog.dismiss()

                page.on("dialog", record_finish_dialog)
                page.get_by_role("button", name="Finish workout").click()
                expect(page).to_have_url(home_url)
                expect(page.get_by_role("heading", name="Workout A", exact=True)).to_be_visible()
                page.remove_listener("dialog", record_finish_dialog)
                assert not finish_dialogs
                expect(page.locator(".weight-guidance")).to_have_count(0)
                note = settings.workout_dir / "2026-10-11 Workout B.md"
                assert "deadlift 40.125 7" in note.read_text()
                assert parse_note(note.read_text()).metadata["therapy_areas"] == "Ankle, Wrist"
                bench = [
                    row for row in parse_note(note.read_text()).rows if row.name == "bench press"
                ]
                assert [row.state for row in bench] == ["performed"] * 3 + ["removed", "performed"]
                assert str(bench[-1].weight) == "35.125"
                page.reload()
                expect(page.get_by_role("heading", name="Workout A", exact=True)).to_be_visible()
                expect(page.locator("#session-form")).to_have_count(0)
                expect(preview.get_by_text("Squat", exact=True)).to_be_visible()
                page.get_by_role("link", name="History", exact=True).click()
                page.locator(f'a.history-link[href="/workouts/{completed_id}"]').click()
                expect(page.locator(".session-bar .pill")).to_have_text("Completed")
                expect(titles.nth(1)).to_have_text("Bench Press")
                expect(areas).to_have_value("Ankle")
                expect(second_area).to_have_value("Wrist")
                expect(areas).to_have_attribute("readonly", "")
                page.get_by_role("button", name="Start Workout A", exact=False).click()
                cancel = page.get_by_role("button", name="Cancel workout", exact=True)
                expect(cancel).to_be_visible()
                expect(page.locator("#workout.htmx-settling")).to_have_count(0)
                # Only the last included set moves Squat behind the unfinished exercises.
                first_set = page.get_by_role("button", name="Squat set 1 complete")
                first_set.click()
                expect(first_set).to_have_attribute("aria-pressed", "true")
                expect(page.locator("#workout.htmx-settling")).to_have_count(0)
                expect(titles.first).to_have_text("Squat")
                page.get_by_role("button", name="Squat set 2 complete").click()
                expect(titles.first).to_have_text("Row")
                expect(titles.last).to_have_text("Squat")
                page.get_by_role("button", name="Expand Squat", exact=True).click()
                first_set.click()
                expect(titles.first).to_have_text("Squat")
                expect(page.locator("#workout.htmx-settling")).to_have_count(0)
                page.get_by_role("spinbutton", name="Squat set 1 weight in lb").fill("")
                page.get_by_role("button", name="Minimize Squat", exact=True).click()
                page.get_by_role("button", name="Mark Squat complete", exact=True).click()
                expect(
                    page.get_by_role("spinbutton", name="Squat set 1 weight in lb")
                ).to_be_visible()
                expect(
                    page.get_by_role("button", name="Minimize Squat", exact=True)
                ).to_be_visible()
                expect(
                    page.get_by_role("region", name="Squat", exact=True).locator(".exercise-status")
                ).to_have_count(0)
                page.once("dialog", lambda dialog: dialog.dismiss())
                cancel.click()
                expect(page.locator(".session-bar .pill")).to_have_text("In progress")
                page.once("dialog", lambda dialog: dialog.accept())
                cancel.click()
                expect(
                    page.get_by_text("Workout cancelled. Start again whenever you’re ready.")
                ).to_be_visible()
                expect(page.get_by_role("heading", name="Workout A", exact=True)).to_be_visible()
                expect(page.locator("#session-form")).to_have_count(0)
                page.get_by_label("Today’s routine").select_option("B")
                expect(preview.get_by_text("Deadlift", exact=True)).to_be_visible()
                page.get_by_role("link", name="Dashboard", exact=True).click()
                expect(
                    page.get_by_role("heading", name="Your training, over time.")
                ).to_be_visible()
                page.get_by_label("Compare", exact=True).select_option("volume")
                page.get_by_label("Date range", exact=True).select_option("0")
                page.get_by_role("button", name="Update dashboard", exact=False).click()
                expect(page.locator("#exercise-chart-title")).to_contain_text(
                    "Load volume over time"
                )
                expect(page.get_by_role("link", name="Dashboard", exact=True)).to_have_attribute(
                    "aria-current", "page"
                )
                assert not errors
                browser.close()
        finally:
            server.should_exit = True
            thread.join(timeout=5)
