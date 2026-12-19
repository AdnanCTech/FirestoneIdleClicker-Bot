"""Start the game when it is not running and get from its startup popups to the main screen."""

from __future__ import annotations

from firestone_clicker import atlas, nav, vision, win
from firestone_clicker.atlas import Point
from firestone_clicker.ctx import Ctx, WindowNotReady

WINDOW_TIMEOUT_S = 90  # on top of the configured wait: a cold Epic launcher, or a patch check
WINDOW_POLL_S = 5
MAX_LAUNCHES = 3


def settle(ctx: Ctx) -> bool:
    """Claim the Offline progress popup and close whatever else is open. True on the main screen."""
    for _ in range(atlas.STARTUP_TRIES):
        band = atlas.OFFLINE_CLAIM_BAND
        boxes = vision.green_boxes(ctx.grab(band), (band[0], band[1]), min_w=atlas.OFFLINE_CLAIM_MIN_W)
        if boxes and nav.found(ctx, atlas.OFFLINE_OPEN):
            x1, y1, x2, y2 = boxes[0]
            if nav.safe_click(ctx, Point((x1 + x2) // 2, (y1 + y2) // 2), boxes[0], 2000):
                ctx.log("startup: offline progress claimed")
        if nav.go_home(ctx):
            return True
        ctx.sleep(atlas.STARTUP_RETRY_MS)
    nav.capture(ctx, "startup_stuck")
    return False


def launch(ctx: Ctx, wait_s: int) -> bool:
    """Start the game through Epic, wait for it to load, bind its window and reach the main screen."""
    ctx.log(f"starting the game, waiting {wait_s}s for it to load")
    try:
        win.launch_game()
    except OSError as e:  # no Epic launcher registered for the link (e.g. a Steam install)
        ctx.log(f"could not start the game: {e}")
        return False
    ctx.sleep(wait_s * 1000)
    waited = 0
    while True:
        try:
            ctx.bind()
            break
        except win.BadWindow as e:
            if waited >= WINDOW_TIMEOUT_S:
                ctx.log(f"the game did not come up: {e}")
                return False
            ctx.sleep(WINDOW_POLL_S * 1000)
            waited += WINDOW_POLL_S
    if not settle(ctx):
        ctx.log("startup: could not reach the main screen")
        return False
    ctx.log("startup: on the main screen")
    return True


class Window:
    """The loop's window check: keeps the game in front and starts it again when it is gone."""

    def __init__(self, ctx: Ctx, wait_s: int) -> None:
        self.ctx = ctx
        self.wait_s = wait_s
        self.launches = 0  # in a row; a window that is still there at the next check resets it

    def ok(self) -> bool:
        """False only after MAX_LAUNCHES starts in a row; WindowNotReady means try next cycle."""
        hwnd = win.find_game_window()
        if hwnd is None:
            if self.launches >= MAX_LAUNCHES:
                self.ctx.log(f"game gone again after {MAX_LAUNCHES} starts in a row")
                return False
            self.launches += 1
            self.ctx.log(f"game window gone (start {self.launches} of {MAX_LAUNCHES})")
            if not launch(self.ctx, self.wait_s):
                raise WindowNotReady("game did not start")
            hwnd = win.find_game_window()
            if hwnd is None:
                raise WindowNotReady("game started but its window is gone")
        else:
            self.launches = 0
        # A remote session (RustDesk, 2026-12-18) left the game restored to a small window and
        # every cycle clicked where it used to be. Before the focus check: its click aims here too.
        try:
            self.ctx.fit(hwnd)
        except win.BadWindow as e:
            raise WindowNotReady(f"game window cannot be maximized: {e}") from e
        # The game must be the foreground window: pynput sends to whatever has focus.
        if win.is_foreground(hwnd):
            return True
        win.activate(hwnd)
        self.ctx.sleep(500)
        if win.is_foreground(hwnd):
            return True
        # Windows refused the focus change: overnight 2026-12-16, after a RustDesk session, every
        # cycle failed this way with the screen unlocked. A real click always takes focus.
        front = win.foreground_desc()
        self.ctx.click(atlas.GAME_CAPTION.x, atlas.GAME_CAPTION.y)
        self.ctx.sleep(500)
        if win.is_foreground(hwnd):
            self.ctx.log(f"game brought to front by a title-bar click (was {front})")
            return True
        raise WindowNotReady(f"game not in front (in front: {win.foreground_desc()})")
