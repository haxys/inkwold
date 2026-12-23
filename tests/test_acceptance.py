"""The brief's fifth promise: something made in the game is played by somebody else, and lasts."""

from __future__ import annotations

import shutil
from pathlib import Path

from engine.game import load_game
from games.long_ebb import build
from tests.servers import service

MADE = [
    "build create area shed The Boat Shed",
    "goto landing.bunkhouse",
    "build create room shed.loft The Sail Loft",
    "build set room shed.loft description Folded sails, and nobody to raise them.",
    "build link up to shed.loft",
    "build create item shed.shuttle a net shuttle",
    "build set item shed.shuttle description Bone, worn thin in the middle.",
    "build set room shed.loft stock+ {item: shed.shuttle}",
    "build create npc shed.wick Wick Amory",
    "build set npc shed.wick description Mending something that is mostly holes.",
    "build set npc shed.wick home landing.bunkhouse",
    "build set npc shed.wick dialogue shed.wick",
    "build create dialogue shed.wick",
    "build set dialogue shed.wick start [{when: {has: shed.shuttle}, go: found}, {go: hello}]",
    'build set dialogue shed.wick nodes.hello {say: "I left my shuttle in the loft.", '
    'options: [{text: "I will fetch it.", do: {begin: shed.shuttle_back}}]}',
    'build set dialogue shed.wick nodes.found {say: "That is the one.", options: '
    '[{text: "Take it.", do: [{take: shed.shuttle}, '
    "{advance: {quest: shed.shuttle_back, stage: returned}}]}]}",
    "build create quest shed.shuttle_back The Shuttle",
    "build set quest shed.shuttle_back summary Wick is missing a shuttle.",
    'build set quest shed.shuttle_back stages.look {journal: "It is in the loft."}',
    'build set quest shed.shuttle_back stages.returned {journal: "Wick has it.", '
    "ending: returned, do: [{pay: 2}]}",
]


async def test_a_quest_made_in_play_is_finished_by_someone_else_and_survives(
    tmp_path: Path,
) -> None:
    shutil.copytree(load_game("long_ebb").content_root, tmp_path / "content")
    async with service(tmp_path / "data", build(tmp_path / "content"), speed=0.2) as world:
        ada = await world.join("Ada", "builder:*")
        for line in MADE:
            await ada.type(line, "Bunkhouse" if line.startswith("goto") else "Drafted")
        # Nobody else can see any of it yet.
        bo = await world.join("Bo")
        await bo.type("down", "Roadhead")
        await bo.type("east", "Bunkhouse")
        await bo.type("up", "up")
        assert not any("Sail Loft" in line for line in bo.lines)
        await ada.type("build publish a shuttle for Wick", "Published")
        await bo.type("talk to wick", "I left my shuttle in the loft.")
        await bo.type("1", "The Shuttle")
        await bo.type("up", "The Sail Loft")
        await bo.type("take shuttle", "You take")
        await bo.type("down", "Bunkhouse")
        await bo.type("talk to wick", "That is the one.")
        await bo.type("1", "returned")
        token = bo.token

    async with service(tmp_path / "data", build(tmp_path / "content"), speed=0.2) as world:
        bo = await world.connect()
        await bo.send(t="hello", token=token)
        await bo.message("joined")
        await bo.type("journal", "The Shuttle — ended: returned.")
        await bo.type("look", "Wick Amory")
        await bo.type("up", "The Sail Loft")
        await bo.type("inventory", "You are carrying")
        cy = await world.join("Cy")
        await cy.type("down", "Roadhead")
        await cy.type("east", "Bunkhouse")
        await cy.type("talk to wick", "I left my shuttle in the loft.")
    assert "Folded sails" in (tmp_path / "content/shed/rooms.yaml").read_text("utf-8")
