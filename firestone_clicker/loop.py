"""Cycle: run each enabled feature, go home between them, pause, repeat."""

from __future__ import annotations

import time
import traceback
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from firestone_clicker import nav, schedule
from firestone_clicker.config import Config
from firestone_clicker.ctx import Ctx, Stopped, UserActive, WindowNotReady
from firestone_clicker.features import (
    alchemist,
    arena,
    campaign_loot,
    daily_missions,
    engineer,
    guardian,
    guild,
    heroes,
    map_missions,
    market,
    oracle,
    oracle_gift,
    pickaxes,
    research,
)

Feature = Callable[[Ctx, Config], None]
FEATURES: list[tuple[str, Feature]] = [
    ("heroes", heroes.run),
    ("guild", guild.run),
    ("guardian", guardian.run),
    ("alchemist", alchemist.run),
    ("oracle", oracle.run),
    ("research", research.run),
    ("map_missions", map_missions.run),
    ("arena", arena.run),
    ("pickaxes", pickaxes.run),
    ("daily_missions", daily_missions.run),
    ("campaign_loot", campaign_loot.run),
    ("engineer", engineer.run),
    ("market", market.run),
    ("oracle_gift", oracle_gift.run),
]
GUILD_KEYS = ("expeditions", "awaken", "ptree")
# Features that run once per window (hours from the config); the feature returns True when done.
SCHEDULED: dict[str, Callable[[Config], list[int]]] = {
    "arena": lambda cfg: cfg.arena_run_at,
    "pickaxes": lambda cfg: cfg.pickaxes_run_at,
    "daily_missions": lambda cfg: cfg.daily_missions_run_at,
    "market": lambda cfg: cfg.market_run_at,
    "oracle_gift": lambda cfg: cfg.oracle_gift_run_at,
}
# Features whose cooldown starts at the claim: run when every_h hours passed since the last True.
INTERVAL: dict[str, Callable[[Config], int]] = {
    "campaign_loot": lambda cfg: cfg.campaign_loot_every_h,
    "engineer": lambda cfg: cfg.engineer_every_h,
}


IDLE_RESUME_S = 300


def enabled(name: str, cfg: Config) -> bool:
    if name == "guild":
        return any(cfg.features.get(k) for k in GUILD_KEYS)
    return bool(cfg.features.get(name))


def _diag(ctx: Ctx, name: str) -> None:
    nav.capture(ctx, f"{name}-{time.strftime('%Y%m%d-%H%M%S')}")


def run_cycle(
    ctx: Ctx,
    cfg: Config,
    only: str | None = None,
    state: schedule.State | None = None,
    now: Callable[[], datetime] = datetime.now,
) -> bool:
    """One pass over the features. Returns False when go_home failed at the end."""
    for name, feature in FEATURES:
        if only is not None and name != only:
            continue
        if only is None and not enabled(name, cfg):
            continue
        mark: str | None = None  # what to store in state when the feature reports done
        if only is None and state is not None and name in SCHEDULED:
            mark = schedule.window(SCHEDULED[name](cfg), now())
            if state.done(name, mark):
                continue
        elif only is None and state is not None and name in INTERVAL:
            t = now()
            if not schedule.due(state.last(name), INTERVAL[name](cfg), t):
                continue
            mark = t.isoformat(timespec="seconds")
        ctx.log(f"--- {name}")
        t0 = time.monotonic()
        try:
            if feature(ctx, cfg) is True and mark is not None and state is not None:
                state.mark(name, mark)
        except (Stopped, UserActive):
            raise
        except Exception:
            ctx.log(f"{name} failed:\n{traceback.format_exc()}")
            _diag(ctx, name)
        home = nav.go_home(ctx)
        ctx.log(f"--- {name} done in {time.monotonic() - t0:.0f}s, back on main: {home}")
        if not home:
            return False
    return nav.go_home(ctx)


def main(
    ctx: Ctx,
    cfg: Config,
    once: str | None,
    single_cycle: bool = False,
    window_ok: Callable[[], bool] = lambda: True,
    state: schedule.State | None = None,
) -> bool:
    """Run cycles until stopped. False means the bot gave up (game window lost)."""
    failures = 0
    resumed = False
    try:
        while True:
            try:
                if not window_ok():
                    ctx.log("exit: game window gone")
                    return False
                if resumed:
                    nav.go_home(ctx)  # the person may have left a dialog open
                    resumed = False
                home = run_cycle(ctx, cfg, once, state)
            except UserActive:
                # The cycle starts over afterwards; a scheduled feature that was cut off is not
                # marked done, so it runs again.
                ctx.log(f"someone is using the PC, pausing until {IDLE_RESUME_S // 60} min without input")
                ctx.wait_idle(IDLE_RESUME_S)
                ctx.log("no input for a while, resuming")
                resumed = True
                continue
            except WindowNotReady as e:
                # A locked screen takes no focus, not even from a click, until it is unlocked: wait it out.
                ctx.log(f"{e}, trying again next cycle")
                if once is not None or single_cycle:
                    return False
                ctx.sleep(cfg.delay_s * 1000)
                continue
            if home:
                failures = 0
            else:
                # Never exit on this: the game dims the screen behind a wifi icon while it has no
                # connection (10+ min on 2026-12-02) and reconnects by itself, so no relaunch
                # either. One capture per streak, not one per cycle.
                failures += 1
                if failures == 1:
                    _diag(ctx, "home")
                ctx.log(f"main screen not reached ({failures} in a row), trying again next cycle")
            if once is not None or single_cycle:
                return True
            ctx.log(f"cycle done, sleeping {cfg.delay_s}s")
            ctx.sleep(cfg.delay_s * 1000)
    except Stopped:
        ctx.log("exit: stop requested")
        return True
    except KeyboardInterrupt:
        ctx.log("exit: Ctrl+C")
        return True
