"""The browser client in a real browser: keyboard only, readable, and shared."""

from __future__ import annotations

import importlib
import re
import shutil
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import pytest
from playwright.async_api import Browser, Error, Page, async_playwright, expect

from engine.content.validation import validate
from engine.content.yaml import dump_yaml, parse_yaml
from engine.game import load_game
from engine.inputs import Tick, TurnClock
from engine.server.building.drafting import form_message
from engine.studio.author import Author
from engine.studio.style import kept
from tests.servers import Service, service

pytestmark = pytest.mark.browser

CONTRAST = """() => {
  const rgb = (value) => {
    const c = document.createElement("canvas").getContext("2d", { willReadFrequently: true });
    c.fillStyle = value; c.fillRect(0, 0, 1, 1);
    return [...c.getImageData(0, 0, 1, 1).data].slice(0, 3);
  };
  const light = (p) => p.map((v) => v / 255)
    .map((v) => (v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4))
    .reduce((sum, v, i) => sum + v * [0.2126, 0.7152, 0.0722][i], 0);
  const probe = document.body.appendChild(document.createElement("i"));
  const token = (name) => { probe.style.color = `var(--${name})`; return light(rgb(getComputedStyle(probe).color)); };
  const out = {};
  for (const ground of ["ground", "sheet"])
    for (const ink of ["ink", "dim", "accent", "person", "thing", "speech", "warn"]) {
      const [a, b] = [token(ink), token(ground)].sort((x, y) => y - x);
      out[`${ink} on ${ground}`] = (a + 0.05) / (b + 0.05);
    }
  probe.remove();
  return out;
}"""  # noqa: E501

UNNAMED = """() => [...document.querySelectorAll("button, input, select, textarea, a[href], meter")]
  .filter((n) => n.checkVisibility())
  .filter((n) => !(n.getAttribute("aria-label") || n.textContent.trim() || n.labels?.length))
  .map((n) => n.outerHTML.slice(0, 120))"""


async def launch(playwright: object) -> Browser:
    """Whatever Chromium this machine has: Playwright's own, Edge, or Chrome."""
    for channel in (None, "msedge", "chrome"):
        try:
            return await playwright.chromium.launch(channel=channel)  # type: ignore[attr-defined,no-any-return]
        except Error:
            continue
    pytest.fail("No browser. Install Edge or Chrome, or run: uv run playwright install chromium")


@asynccontextmanager
async def opened(
    tmp_path: Path, name: str = "long_ebb", starting: int | None = None
) -> AsyncIterator[tuple[Service, Browser]]:
    """A game and a browser. ``starting`` is the minute of the day, set before anybody stirs."""
    game = load_game(name)
    if name != "dead_air":  # Nothing is built in it here.
        shutil.copytree(game.content_root, tmp_path / "content")
        game = importlib.import_module(f"games.{name}").build(tmp_path / "content")
    async with (
        service(tmp_path / "data", game, speed=0.2) as world,
        async_playwright() as playwright,
    ):
        if starting is not None:
            world.host.submit(TurnClock(minute_of_day=starting))
        browser = await launch(playwright)
        try:
            yield world, browser
        finally:
            await browser.close()


async def enter(world: Service, browser: Browser, name: str, **options: object) -> Page:
    context = await browser.new_context(**options)  # type: ignore[arg-type]
    page = await context.new_page()
    page.on("pageerror", lambda error: pytest.fail(str(error)))
    await page.goto(world.url)
    await expect(page.locator("#name")).to_be_focused()
    await page.keyboard.type(name)
    await page.keyboard.press("Enter")
    await expect(page.locator("#input")).to_be_focused()
    return page


async def say(page: Page, words: str, answer: str) -> None:
    await page.keyboard.type(words)
    await page.keyboard.press("Escape")  # Close suggestions, if any opened.
    if await page.locator("#input").input_value() != words:
        await page.locator("#input").fill(words)
    await page.keyboard.press("Enter")
    await expect(page.locator("#log")).to_contain_text(answer)


async def test_a_newcomer_plays_with_only_a_keyboard(tmp_path: Path) -> None:
    async with opened(tmp_path) as (world, browser):
        page = await enter(world, browser, "Ada")
        await say(page, "take crate", "You take")
        await say(page, "down", "Roadhead")
        # Go on by the buttons, reached with the keyboard alone.
        await page.keyboard.press("Alt+h")
        south = page.locator('#exits [data-cmd="go south"]')
        for _ in range(8):
            if await south.evaluate("(n) => n === document.activeElement"):
                break
            await page.keyboard.press("Tab")
        await expect(south).to_be_focused()
        await page.keyboard.press("Enter")
        await expect(page.locator("#here-title")).to_have_text("Weighhouse")
        await page.keyboard.press("/")
        await expect(page.locator("#input")).to_be_focused()
        await say(page, "talk to oda", "crate")
        await expect(page.locator("#offers .answer").first).to_be_visible()
        await say(page, "1", "tallies")
        # The map has a list that does the same job, and a key that goes to it.
        await page.keyboard.press("Alt+m")
        await expect(page.locator("#places summary")).to_be_focused()
        await page.keyboard.press("Enter")
        await page.keyboard.press("Tab")
        await expect(page.locator("#places-list button").first).to_be_focused()


async def test_completion_and_history(tmp_path: Path) -> None:
    async with opened(tmp_path) as (world, browser):
        page = await enter(world, browser, "Ada")
        await page.keyboard.type("take cra")
        option = page.locator("#completions [role=option]").first
        await expect(option).to_contain_text("crate")
        await page.keyboard.press("ArrowDown")
        await expect(page.locator("#input")).to_have_attribute("aria-activedescendant", "option-0")
        await page.keyboard.press("Tab")
        await expect(page.locator("#input")).to_have_value(re.compile("^take crate"))
        await page.keyboard.press("Enter")
        await expect(page.locator("#log")).to_contain_text("You take")
        await say(page, "time", "on day 1")
        await page.keyboard.press("ArrowUp")
        await expect(page.locator("#input")).to_have_value("time")
        await page.keyboard.press("ArrowUp")
        await expect(page.locator("#input")).to_have_value(re.compile("^take crate"))
        await page.keyboard.press("ArrowDown")
        await page.keyboard.press("ArrowDown")
        await expect(page.locator("#input")).to_have_value("")


async def test_two_browsers_share_a_world_and_a_reload_changes_nothing(tmp_path: Path) -> None:
    async with opened(tmp_path) as (world, browser):
        ada = await enter(world, browser, "Ada")
        bo = await enter(world, browser, "Bo")
        await say(ada, "say <b>hello</b> Bo", "You say")
        await expect(bo.locator("#log")).to_contain_text("Ada says, “<b>hello</b> Bo”")
        assert await bo.locator("#log b").count() == 0
        await expect(bo.locator("#people")).to_contain_text("Ada")
        await say(bo, "down", "Roadhead")
        before = await bo.locator("#log .line:not(.l-typed)").all_text_contents()
        await bo.reload()
        await expect(bo.locator("#here-title")).to_have_text("Roadhead")
        after = await bo.locator("#log .line:not(.l-typed)").all_text_contents()
        assert after[: len(before)] == before


async def test_leaving_offers_a_way_back(tmp_path: Path) -> None:
    async with opened(tmp_path) as (world, browser):
        page = await enter(world, browser, "Ada")
        await say(page, "talk to tam", "End of the road")
        await say(page, "lokk", "Did you mean")
        await expect(page.locator("#offers .answer").first).to_contain_text("harbour")
        await say(page, "bye", "let the conversation rest")
        await say(page, "quit", "Your place will be kept")
        await expect(page.locator("#input")).to_be_disabled()
        await expect(page.locator("#return")).to_be_focused()
        await page.keyboard.press("Enter")
        await expect(page.locator("#here-title")).to_have_text("Tail of the Salt Cart")
        await expect(page.locator("#input")).to_be_enabled()


async def test_a_lost_connection_heals_itself(tmp_path: Path) -> None:
    async with opened(tmp_path) as (world, browser):
        page = await enter(world, browser, "Ada")
        await say(page, "time", "on day 1")
        count = await page.locator("#log .line").count()
        world.host.sessions["player/ada"].client.close()
        await expect(page.locator("#link")).to_contain_text("Reconnecting")
        await expect(page.locator("#link")).to_have_text("")
        await say(page, "look", "salt bags")
        assert await page.locator("#log .line").count() > count
        texts = await page.locator("#log .line.t-notice").all_text_contents()
        assert len(texts) == len(set(texts)), "lines were shown twice after reconnecting"


async def test_a_builder_edits_with_the_form_and_everyone_sees_it(tmp_path: Path) -> None:
    async with opened(tmp_path) as (world, browser):
        page = await enter(world, browser, "Ada")
        bo = await enter(world, browser, "Bo")
        account = world.host.store.account("Ada")
        assert account is not None
        world.host.set_grants(account, ["builder:*"])
        await page.locator("#input").fill("build edit room landing.tailgate")
        await page.keyboard.press("Enter")
        name = page.get_by_label("name (required)", exact=True)
        await expect(name).to_have_value("Tail of the Salt Cart")
        await expect(name).to_be_focused()
        assert not await page.evaluate(UNNAMED)
        await name.fill("")
        await page.get_by_role("button", name="Save draft").click()
        await expect(page.locator("#editor-problems li")).to_be_visible()
        await name.fill("Back of the Cart")
        await page.get_by_role("button", name="Save draft").click()
        await expect(page.locator("#editor-problems")).to_contain_text("Draft saved")
        await expect(bo.locator("#here-title")).to_have_text("Tail of the Salt Cart")
        await page.locator("#ed-publish").click()
        await expect(bo.locator("#here-title")).to_have_text("Back of the Cart")
        text = (tmp_path / "content/landing/rooms.yaml").read_text("utf-8")
        assert "name: Back of the Cart" in text


async def test_the_form_and_the_text_are_one_draft(tmp_path: Path) -> None:
    async with opened(tmp_path) as (world, browser):
        page = await enter(world, browser, "Ada")
        account = world.host.store.account("Ada")
        assert account is not None
        world.host.set_grants(account, ["builder:*"])
        await page.locator("#input").fill("build edit item landing.crate")
        await page.keyboard.press("Enter")
        name = page.get_by_label("name (required)", exact=True)
        source, found = page.locator("#editor-text"), page.locator("#editor-problems")
        await name.fill("oak crate")
        await page.locator("#as-text").click()
        await expect(source).to_have_value(re.compile("name: oak crate"))
        good = await source.input_value()
        await source.fill(good.replace("oak crate", "brass crate"))
        await page.locator("#as-form").click()
        await expect(name).to_have_value("brass crate")
        await page.locator("#as-text").click()
        await expect(source).to_have_value(re.compile("name: brass crate"))
        await source.fill("name: a: b")
        await page.locator("#ed-publish").click()
        await expect(found).to_contain_text("isn't valid YAML")
        await expect(page.locator("#editor")).to_be_visible()
        assert "brass" not in (tmp_path / "content/landing/items.yaml").read_text("utf-8")


@pytest.mark.parametrize("name", ["long_ebb", "cairnhold"])
async def test_every_definition_opens_in_the_form_and_saves_unchanged(
    tmp_path: Path, name: str
) -> None:
    """The form is drawn from messages like the server's, without waiting on a connection."""
    script = """async (message) => {
      const { openEditor } = await import("/static/editor.js");
      let sent;
      openEditor(message, (body) => { sent = body; }, () => {});
      document.querySelector("#editor-form").requestSubmit();
      document.querySelector("#editor").close();
      return sent?.raw;
    }"""
    everyone = Author("Ada", ("builder:*",))
    async with opened(tmp_path, name) as (world, browser):
        page = await enter(world, browser, "Ada")
        studio = world.host.studio
        for type, kind in world.host.content.types.by_name.items():
            example = parse_yaml(re.sub(r"\{\w+\}", "x.y", kind.example))
            wanted = [(e.id, e.raw) for e in world.host.content.entries.values() if e.type == type]
            for id, raw in [("x.new", example), *wanted]:
                message = form_message(studio, everyone, type, id, raw)
                saved = await page.evaluate(script, message)
                assert saved is not None, f"{type} {id} did not open"
                before, faults = validate(kind, id, raw, studio.live().book)
                after, _ = validate(kind, id, saved, studio.live().book)
                assert before is not None, faults
                assert repr(after) == repr(before), f"{type} {id} was changed by saving it"
                written = dump_yaml(kept(raw, saved, studio.live().book))
                assert written == dump_yaml(raw), f"{type} {id} was rewritten by saving it"


FOX = {
    "npc wood.fox": """
name: ash fox
plural: ash foxes
description: The colour of a cold hearth.
pronouns: it
many: true
home: hold.wall
""",
    "item wood.brush": "{name: grey brush, description: Soft., bulk: 0, tags: [material]}",
    "foe wood.fox": """
npc: wood.fox
health: 2
blows: [pass.bite]
wary: 60
spoils: [{item: wood.brush}]
""",
    "item wood.ruff": """
name: fox ruff
description: It tickles.
bulk: 1
worth: 20
tags: [armour]
wear: neck
lends: {warmth: 5}
""",
    "recipe wood.ruff": "{makes: wood.ruff, station: bench, needs: {wood.brush: 1}, at: 1}",
    "boon wood.cunning": """
name: cunning
summary: It adds {n} to your stealth.
lends: {stealth: 9}
into: [neck]
worth: 30
found_on: [wood.ruff]
""",
    "errand wood.foxes": """
name: Foxes on the Wall
giver: hold.hob
goal: felled
asks: ["There's {what} up here with me."]
thanks: ["It's quiet now. I miss them."]
tasks: [{npc: wood.fox, at: hold.wall, each: [{pay: 5}]}]
""",
}
"""A creature, a thing to make from it, something to bind, and work, as a builder types them."""


async def test_a_builder_adds_to_cairnhold_without_any_python(tmp_path: Path) -> None:
    # Hob is on the wall only at night. By day he is off to bed, and changing the clock once he
    # has left would find him on his way back.
    async with opened(tmp_path, "cairnhold", starting=18 * 60) as (world, browser):
        page = await enter(world, browser, "Ada")
        account = world.host.store.account("Ada")
        assert account is not None
        world.host.set_grants(account, ["builder:*"])
        found = page.locator("#editor-problems")
        for what, words in FOX.items():
            await say(page, f"build create {what}", f"Drafted {what}")
            await page.locator("#input").fill(f"build edit {what}")
            await page.keyboard.press("Enter")
            await expect(page.locator("#editor")).to_be_visible()
            await page.locator("#as-text").click()
            await page.locator("#editor-text").fill(words.strip())
            await page.get_by_role("button", name="Save draft").click()
            await expect(found).to_contain_text("Draft saved")
            await page.keyboard.press("Escape")
            await expect(page.locator("#editor")).to_be_hidden()
        await say(page, "build publish foxes", "Published")

        bo = await enter(world, browser, "Bo")
        world.host.simulation.world.spawn_npc("wood.fox", "room/hold.wall")
        await say(bo, "up", "ash fox is here")
        await say(bo, "work", "ash fox up here with me")
        await say(bo, "accept", "you take it on")
        await say(bo, "attack fox", "You go for the ash fox")
        await expect(bo.locator("#log")).to_contain_text("grey brush from it", timeout=60_000)
        await say(bo, "work", "It's quiet now. I miss them.")
        await say(bo, "down", "The Gatehouse")
        await say(bo, "west", "The Square")
        await say(bo, "north", "The Smithy")
        await say(bo, "make fox ruff", "You start on the fox ruff")
        await expect(bo.locator("#log")).to_contain_text("You make", timeout=60_000)
        await say(bo, "wear fox ruff", "You put on")
        await say(bo, "south", "The Square")
        await say(bo, "west", "tower")
        await say(bo, "remove fox ruff", "You take off")
        await say(bo, "unmake fox ruff", "You can bind things of cunning now.")


async def test_a_save_is_not_called_done_until_it_is(tmp_path: Path) -> None:
    async with opened(tmp_path) as (world, browser):
        page = await enter(world, browser, "Ada")
        account = world.host.store.account("Ada")
        assert account is not None
        world.host.set_grants(account, ["builder:*"])
        await page.locator("#input").fill("build edit item landing.crate")
        await page.keyboard.press("Enter")
        await page.locator("#as-text").click()
        text, found = page.locator("#editor-text"), page.locator("#editor-problems")
        save = page.get_by_role("button", name="Save draft")
        await text.fill("{name: tin crate, description: Dented.}")
        await save.click()
        await expect(found).to_contain_text("Draft saved")
        await page.evaluate("() => { WebSocket.prototype.send = () => {}; }")  # Lost on the way.
        await text.fill("{name: tin crate, description: Dented twice.}")
        await save.click()
        await expect(found).to_have_text("Saving…")


async def test_the_form_loses_nothing_that_was_typed(tmp_path: Path) -> None:
    async with opened(tmp_path) as (world, browser):
        page = await enter(world, browser, "Ada")
        account = world.host.store.account("Ada")
        assert account is not None
        world.host.set_grants(account, ["builder:*"])
        await page.locator("#input").fill("build edit room landing.tailgate")
        await page.keyboard.press("Enter")
        found, editor = page.locator("#editor-problems"), page.locator("#editor")
        details = page.locator("#editor-fields > .fields > details", has_text="details").first
        save = page.get_by_role("button", name="Save draft")
        await save.click()
        await expect(found).to_contain_text("no draft")
        await details.evaluate("node => { node.open = true; }")
        await details.get_by_role("button", name="Add to").last.click()
        await details.locator("textarea").last.fill("A long thought about the stove.")
        await save.click()
        await expect(found).to_contain_text("has no name")
        await page.keyboard.press("Escape")
        await expect(found).to_contain_text("not saved")
        await expect(editor).to_be_visible()
        await details.locator(".map-key").last.fill("stove")
        await page.evaluate("""() => {
          window.Real = WebSocket;
          window.WebSocket = class { constructor() { setTimeout(() => this.onclose(), 50); } };
          WebSocket.OPEN = 1;
        }""")
        world.host.sessions["player/ada"].client.close()
        await expect(page.locator("#link")).to_contain_text("lost")
        await save.click()
        await expect(found).to_contain_text("connection is down")
        await page.evaluate("() => { window.WebSocket = window.Real; }")
        await expect(found).to_contain_text("Draft saved", timeout=20_000)
        await page.locator("#editor-close").click()
        await expect(editor).to_be_hidden()
        draft = world.host.store.drafts("Ada")[0]
        assert "stove" in draft.raw["details"]


@pytest.mark.parametrize("name", ["long_ebb", "dead_air", "cairnhold"])
@pytest.mark.parametrize("light", ["light", "dark"])
async def test_every_colour_can_be_read(tmp_path: Path, name: str, light: str) -> None:
    async with opened(tmp_path, name) as (world, browser):
        page = await enter(world, browser, "Ada", color_scheme=light)
        ratios = await page.evaluate(CONTRAST)
        assert {k: round(v, 2) for k, v in ratios.items() if v < 4.5} == {}


SCROLL_UP = """async (log) => {
  log.scrollTop = 0;  // Heard about in the next frame, however busy the machine is.
  for (let i = 0; i < 2; i++) await new Promise(requestAnimationFrame);
}"""
AT_END = """() => {
  const log = document.getElementById("log");
  return log.scrollHeight > log.clientHeight
    && log.scrollHeight - log.scrollTop - log.clientHeight < 3;
}"""


@pytest.mark.parametrize("name", ["long_ebb", "dead_air", "cairnhold"])
async def test_everything_has_a_name_and_fits_a_phone(tmp_path: Path, name: str) -> None:
    async with opened(tmp_path, name) as (world, browser):
        page = await enter(world, browser, "Ada", viewport={"width": 375, "height": 700})
        for _ in range(6):
            await say(page, "look", "Ways out")
        await page.set_viewport_size({"width": 375, "height": 380})  # As when a keyboard opens.
        await page.wait_for_function(AT_END)
        await page.locator("#log").evaluate(SCROLL_UP)
        await page.set_viewport_size({"width": 375, "height": 420})
        await page.wait_for_timeout(100)
        assert await page.locator("#log").evaluate("log => log.scrollTop") < 50
        await page.locator("#toggle-side").click()
        await expect(page.locator("#side")).to_be_visible()
        assert await page.evaluate(UNNAMED) == []
        wide = "document.documentElement.scrollWidth - document.documentElement.clientWidth"
        assert await page.evaluate(wide) == 0
        await page.keyboard.press("Escape")
        await expect(page.locator("#input")).to_be_focused()
        assert await page.locator("#log").get_attribute("aria-live") == "polite"


async def test_the_clock_ticks_and_leaves_buttons_beside_it_alone(tmp_path: Path) -> None:
    async with opened(tmp_path, "dead_air") as (world, browser):
        page = await enter(world, browser, "Ada")
        await say(page, "in and sign in", "You sign")
        await expect(page.locator("#panels")).to_contain_text("Mic")  # Drawn after signing in.
        button = page.locator("#panels button").first
        await button.focus()
        kept = await button.element_handle()
        clock = page.locator("#clock")
        for _ in range(3):
            before = await clock.inner_text()
            world.host.submit(Tick())
            for session in world.host.sessions.values():
                session.pulse()
            await expect(clock).not_to_have_text(before)
        assert kept
        assert await kept.evaluate("node => node.isConnected")
        await expect(button).to_be_focused()


@pytest.mark.parametrize("size", [(1024, 700), (375, 600)])
async def test_a_pinned_panel_is_always_in_sight(tmp_path: Path, size: tuple[int, int]) -> None:
    async with opened(tmp_path, "cairnhold") as (world, browser):
        page = await enter(world, browser, "Ada", viewport={"width": size[0], "height": size[1]})
        health = page.locator("#pinned meter[aria-label='Health']")
        await expect(health).to_be_in_viewport()
        await expect(page.locator("#pinned")).to_contain_text("100 of 100")
        await expect(page.locator("#panels meter[aria-label='Health']")).to_have_count(0)


@pytest.mark.parametrize("size", [(1024, 700), (375, 600)])
async def test_a_sheet_opens_over_the_story_and_redraws(
    tmp_path: Path, size: tuple[int, int]
) -> None:
    async with opened(tmp_path, "cairnhold") as (world, browser):
        page = await enter(world, browser, "Ada", viewport={"width": size[0], "height": size[1]})
        await page.get_by_role("button", name="Skills", exact=True).click()
        sheet = page.locator("#sheet")
        await expect(sheet).to_be_visible()
        await expect(sheet).to_contain_text("Arms 10")
        await expect(page.locator("#log")).not_to_contain_text("Arms 10")
        await sheet.get_by_text("Arms", exact=True).click()
        await expect(page.locator("#sheet-title")).to_have_text("Arms")
        await expect(sheet).to_contain_text("Firm Grip")
        await sheet.get_by_role("button", name="All your skills").click()
        await expect(sheet.get_by_role("button", name="Arms", exact=True)).to_be_visible()
        await page.keyboard.press("Escape")
        await expect(sheet).to_be_hidden()
        await expect(page.locator("#input")).to_be_focused()
        await page.reload()
        await expect(page.locator("#log")).to_contain_text("Ide")
        await expect(sheet).to_be_hidden()


async def test_a_sheet_closes_once_there_is_nothing_more_to_show_on_it(tmp_path: Path) -> None:
    async with opened(tmp_path, "cairnhold") as (world, browser):
        page = await enter(world, browser, "Ada")
        await page.keyboard.type("past")
        await page.keyboard.press("Enter")
        sheet, log = page.locator("#sheet"), page.locator("#log")
        await expect(sheet).to_contain_text("Hedge healer")
        await sheet.locator('[data-cmd="past hedge healer"]').click()
        await expect(sheet).to_be_hidden()
        await expect(page.locator("#input")).to_be_focused()
        await page.wait_for_timeout(1500)  # Long enough to have asked several times over.
        assert (await log.inner_text()).count("You were a hedge healer.") == 1


async def test_one_letter_and_tab_answer_a_blow(tmp_path: Path) -> None:
    async with opened(tmp_path, "cairnhold") as (world, browser):
        page = await enter(world, browser, "Ada")
        for words, seen in [("north", "The North Road"), ("east", "The Thicket")]:
            await say(page, words, seen)
        await expect(page.locator("#log")).to_contain_text("grey wolf", timeout=60_000)
        await say(page, "attack wolf", "You go for the grey wolf")
        await expect(page.locator("#log")).to_contain_text("dodge or shove?", timeout=60_000)
        quick = page.locator("#urgent").get_by_role("button", name="Dodge")
        await expect(quick).to_be_in_viewport()
        for turn in (1, 2):  # The second must work as the first did.
            await expect(quick).to_be_visible(timeout=60_000)
            await page.keyboard.type("b")
            await page.keyboard.press("Tab")
            await expect(page.locator("#input")).to_have_value("block")
            await page.keyboard.press("Enter")
            guards = page.locator("#log").get_by_text("You get your guard up")
            await expect(guards).to_have_count(turn)
            await expect(page.locator("#input")).to_be_focused()
            await expect(quick).to_be_hidden(timeout=60_000)
        assert await page.locator("#log [role=alert]").count() >= 2
        assert not await page.locator("#log p:first-child button:not([tabindex='-1'])").count()


async def test_a_stack_can_be_dropped_one_or_all_at_once(tmp_path: Path) -> None:
    async with opened(tmp_path, "cairnhold") as (world, browser):
        page = await enter(world, browser, "Ada")
        for _ in range(4):
            world.host.simulation.world.spawn("craft.iron_bar", "player/ada")
        await page.keyboard.type("look")
        await page.keyboard.press("Enter")
        mine, log = page.locator("#inventory"), page.locator("#log")
        await mine.get_by_role("button", name="Drop one iron bar").click()
        await expect(mine).to_contain_text("3 iron bars")
        await expect(log).to_contain_text("Drop one iron bar")
        await mine.get_by_role("button", name="Drop all 3 iron bars").click()
        await expect(mine).not_to_contain_text("iron bar")
        lying = page.locator("#items")
        await lying.get_by_role("button", name="Take all 4 iron bars").click()
        await expect(mine).to_contain_text("4 iron bars")
        await expect(mine.get_by_role("button", name="Drop 4 iron bars")).to_have_count(0)
        for thing in ("sword", "shield", "coat"):
            await lying.get_by_role("button", name=re.compile(f"Take .*{thing}")).click()
        await expect(mine).to_contain_text("quilted coat")
        await lying.get_by_role("button", name="Take plain sword").click()
        await expect(log).to_contain_text("You have a plain sword already.")
        await mine.get_by_role("button", name="Drop plain sword").click()
        await expect(log).to_contain_text("Ide puts what you don't need back on the rack.")
        await expect(lying).not_to_contain_text("2 plain swords")
