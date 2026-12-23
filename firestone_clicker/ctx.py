"""The side effects (grab, click/move/drag, key, sleep) behind one object so features are testable."""

from __future__ import annotations

import logging
import threading
import time

import numpy as np

from firestone_clicker import atlas, win

Rect = tuple[int, int, int, int]
log = logging.getLogger("firestone")


class Stopped(Exception):
    pass


class UserActive(Exception):
    """Someone used the mouse or keyboard since the bot's last input."""


class WindowNotReady(Exception):
    """The game cannot take input this cycle (not in front, or a start failed); try the next one."""


# Windows counts the bot's own clicks as input too, so only input this long after the bot's
# last one is taken as a person: it covers the delay before Windows stamps a sent click
# (0-15 ms, measured 2026-12-22). It was 1000 ms, longer than the 800 ms go_home leaves
# between clicks, so a person moving the mouse there was never noticed.
USER_MARGIN_MS = 250


class Ctx:
    dry_run: bool = False

    def __init__(self) -> None:
        self.stop = threading.Event()

    def grab(self, rect: Rect) -> np.ndarray:  # inclusive logical rect -> BGRA
        raise NotImplementedError

    def move(self, x: int, y: int) -> None:
        raise NotImplementedError

    def click(self, x: int, y: int) -> None:
        raise NotImplementedError

    def drag(self, x1: int, y1: int, x2: int, y2: int) -> None:
        raise NotImplementedError

    def key(self, name: str) -> None:
        raise NotImplementedError

    def key_hold(self, name: str, ms: int) -> None:
        raise NotImplementedError

    def sleep(self, ms: float) -> None:
        raise NotImplementedError

    def wait_idle(self, s: int) -> None:
        """Block until nobody has touched the mouse or keyboard for `s` seconds."""
        raise NotImplementedError

    def fit(self, hwnd: int) -> None:
        """Make sure the game window is maximized and coordinates point at it."""
        raise NotImplementedError

    def log(self, msg: str) -> None:
        log.info(msg)


class LiveCtx(Ctx):
    def __init__(self, dry_run: bool = False) -> None:
        super().__init__()
        self.dry_run = dry_run
        self.offset = (0, 0)
        self._sct = None
        self._mouse = None
        self._kb = None
        self._mine = win.tick_ms()  # when the bot last sent input

    def attach(self, client: win.Rect) -> None:
        self.offset = (client[0] - atlas.REF_ORIGIN[0], client[1] - atlas.REF_ORIGIN[1])

    def bind(self) -> None:
        """Find, focus and maximize the game and aim this context at its client area."""
        hwnd = win.find_game_window()
        if hwnd is None:
            raise win.BadWindow("Firestone.exe window not found")
        win.activate(hwnd)
        self.hwnd = hwnd
        self.attach(win.maximize(hwnd))

    def fit(self, hwnd: int) -> None:
        """Maximize the game again if it was restored or resized, and re-aim at its client area."""
        if win.is_fit(hwnd):
            self.attach(win.client_rect(hwnd))
        else:
            self.log(f"game window not maximized ({win.client_rect(hwnd)}), maximizing it again")
            self.attach(win.maximize(hwnd))
        self.hwnd = hwnd

    @classmethod
    def connect(cls, dry_run: bool = False) -> "LiveCtx":
        ctx = cls(dry_run=dry_run)
        ctx.bind()
        return ctx

    def save_png(self, path: str) -> None:
        import mss.tools

        img = self.grab((0, atlas.REF_ORIGIN[1], 1919, atlas.REF_ORIGIN[1] + atlas.REF_SIZE[1] - 1))
        mss.tools.to_png(img[:, :, [2, 1, 0]].tobytes(), (img.shape[1], img.shape[0]), output=path)

    def _screen(self, x: int, y: int) -> tuple[int, int]:
        return x + self.offset[0], y + self.offset[1]

    def grab(self, rect: Rect) -> np.ndarray:
        import mss

        if self._sct is None:
            self._sct = mss.mss()
        x1, y1, x2, y2 = rect
        sx, sy = self._screen(x1, y1)
        shot = self._sct.grab({"left": sx, "top": sy, "width": x2 - x1 + 1, "height": y2 - y1 + 1})
        return np.frombuffer(shot.raw, dtype=np.uint8).reshape(shot.height, shot.width, 4)

    def _devices(self):
        if self._mouse is None:
            from pynput import keyboard, mouse

            self._mouse = mouse.Controller()
            self._kb = keyboard.Controller()
            self._Button = mouse.Button
            self._Key = keyboard.Key
        return self._mouse, self._kb

    def _keyobj(self, name: str):
        return getattr(self._Key, name) if len(name) > 1 else name

    def _check_user(self) -> None:
        if self.stop.is_set():
            raise Stopped()
        if win.ms_between(self._mine, win.last_input_ms()) > USER_MARGIN_MS:
            raise UserActive()

    def _sent(self) -> None:
        self._mine = win.tick_ms()

    def wait_idle(self, s: int) -> None:
        while (idle := win.ms_between(win.last_input_ms(), win.tick_ms())) < s * 1000:
            self.sleep(s * 1000 - idle)  # wakes when s seconds would have passed since that input
        self._sent()  # the person's input is now old news

    def move(self, x: int, y: int) -> None:
        if self.dry_run:
            self.log(f"dry: move {x},{y}")
            return
        m, _ = self._devices()
        self._check_user()
        m.position = self._screen(x, y)
        self._sent()

    def click(self, x: int, y: int) -> None:
        if self.dry_run:
            self.log(f"dry: click {x},{y}")
            return
        m, _ = self._devices()
        self._check_user()
        m.position = self._screen(x, y)
        m.click(self._Button.left)
        self._sent()

    def drag(self, x1: int, y1: int, x2: int, y2: int) -> None:
        if self.dry_run:
            self.log(f"dry: drag {x1},{y1} -> {x2},{y2}")
            return
        m, _ = self._devices()
        self._check_user()
        try:
            self._drag(m, x1, y1, x2, y2)
        finally:
            self._sent()

    def _drag(self, m, x1: int, y1: int, x2: int, y2: int) -> None:
        m.position = self._screen(x1, y1)
        time.sleep(0.15)
        m.press(self._Button.left)
        time.sleep(0.15)
        steps = 20  # Unity needs the pointer to travel, not jump, to treat it as a pan
        for i in range(1, steps + 1):
            m.position = self._screen(x1 + (x2 - x1) * i // steps, y1 + (y2 - y1) * i // steps)
            time.sleep(0.02)
        time.sleep(0.15)
        m.release(self._Button.left)

    def key(self, name: str) -> None:
        if self.dry_run:
            self.log(f"dry: key {name}")
            return
        _, kb = self._devices()
        self._check_user()
        kb.tap(self._keyobj(name))
        self._sent()

    def key_hold(self, name: str, ms: int) -> None:
        if self.dry_run:
            self.log(f"dry: hold {name} {ms}ms")
            return
        _, kb = self._devices()
        self._check_user()
        k = self._keyobj(name)
        kb.press(k)
        try:
            self.sleep(ms)
        finally:
            kb.release(k)
            self._sent()

    def sleep(self, ms: float) -> None:
        end = time.monotonic() + ms / 1000
        while True:
            if self.stop.is_set():
                raise Stopped()
            left = end - time.monotonic()
            if left <= 0:
                return
            self.stop.wait(min(0.1, left))


class FakeCtx(Ctx):
    """Scripted screens: each click advances to the next screen while one remains."""

    def __init__(self, screens: list[np.ndarray]) -> None:
        super().__init__()
        self.screens = screens
        self.i = 0
        self.clicks: list[tuple[int, int]] = []
        self.drags: list[tuple[int, int, int, int]] = []
        self.moves: list[tuple[int, int]] = []
        self.keys: list[str] = []
        self.key_holds: list[tuple[str, int]] = []
        self.sleeps: list[float] = []
        self.logs: list[str] = []
        self.saved: list[str] = []
        self.idle_waits: list[int] = []
        self.fits: list[int] = []

    def grab(self, rect: Rect) -> np.ndarray:
        x1, y1, x2, y2 = rect
        return self.screens[self.i][y1 : y2 + 1, x1 : x2 + 1]

    def move(self, x: int, y: int) -> None:
        self.moves.append((x, y))

    def click(self, x: int, y: int) -> None:
        self.clicks.append((x, y))
        if self.i + 1 < len(self.screens):
            self.i += 1

    def drag(self, x1: int, y1: int, x2: int, y2: int) -> None:
        self.drags.append((x1, y1, x2, y2))
        if self.i + 1 < len(self.screens):
            self.i += 1

    def key(self, name: str) -> None:
        self.keys.append(name)

    def key_hold(self, name: str, ms: int) -> None:
        self.key_holds.append((name, ms))

    def sleep(self, ms: float) -> None:
        self.sleeps.append(ms)

    def wait_idle(self, s: int) -> None:
        self.idle_waits.append(s)

    def fit(self, hwnd: int) -> None:
        self.fits.append(hwnd)

    def log(self, msg: str) -> None:
        self.logs.append(msg)

    def save_png(self, path: str) -> None:
        self.saved.append(path)


def install_hotkey(stop: threading.Event) -> None:
    """Win+Esc sets the stop event."""
    from pynput import keyboard

    held: set = set()

    def on_press(k):
        held.add(k)
        if k == keyboard.Key.esc and (keyboard.Key.cmd in held or keyboard.Key.cmd_l in held or keyboard.Key.cmd_r in held):
            stop.set()

    def on_release(k):
        held.discard(k)

    keyboard.Listener(on_press=on_press, on_release=on_release, daemon=True).start()
