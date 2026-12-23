"""How the running world is doing."""

from __future__ import annotations

import time
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from engine.server.host import Host


def status(host: Host) -> dict[str, Any]:
    """Vital signs, as data. The admin view and tests read the same numbers."""
    world, metrics = host.simulation.world, host.metrics
    command_time, tick_time = metrics.histogram("command"), metrics.histogram("tick")
    return {
        "game": host.game.title,
        "uptime": int(time.monotonic() - host.started),
        "clock": f"day {world.day}, {world.clock}",
        "tick": world.tick,
        "players": [
            {"name": world.name(p), "at": world.name(p.place or "")} for p in world.players()
        ],
        "npcs": sum(1 for _ in world.of_kind("npc")),
        "entities": len(world.entities),
        "command_ms": [round(command_time.percentile(p) * 1000, 2) for p in (50, 95, 99)],
        "tick_ms": [round(tick_time.percentile(p) * 1000, 2) for p in (50, 95, 99)],
        "lateness_ms": round(metrics.histogram("tick_lateness").percentile(95) * 1000, 2),
        "checkpoint_ms": round(metrics.histogram("checkpoint").percentile(95) * 1000, 2),
        "errors": host.recent.errors,
        "recent": list(host.recent.records)[-10:],
        "content_problems": [str(p) for p in host.problems[:20]],
        "counters": dict(metrics.counters),
    }
