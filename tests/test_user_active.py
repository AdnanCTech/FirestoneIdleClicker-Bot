import pytest

from firestone_clicker import win
from firestone_clicker.ctx import LiveCtx, UserActive


class _Mouse:
    def __init__(self):
        self.position = (0, 0)
        self.clicks = 0

    def click(self, button):
        self.clicks += 1


def _ctx(monkeypatch, clock):
    """A LiveCtx with fake devices; `clock` holds 'now' and 'last' input tick counts."""
    monkeypatch.setattr(win, "tick_ms", lambda: clock["now"])
    monkeypatch.setattr(win, "last_input_ms", lambda: clock["last"])
    c = LiveCtx()
    c._mouse, c._kb, c._Button = _Mouse(), object(), type("B", (), {"left": 1})
    return c


def test_the_bots_own_click_is_not_a_person(monkeypatch):
    clock = {"now": 10_000, "last": 9_000}
    c = _ctx(monkeypatch, clock)
    c.click(5, 5)
    clock["last"] = clock["now"] + 100  # Windows stamps the sent click a little later
    c.click(6, 6)
    assert c._mouse.clicks == 2


def test_a_person_between_quick_clicks_pauses(monkeypatch):
    # go_home clicks every 800 ms; a mouse move 400 ms after a click must still count.
    clock = {"now": 10_000, "last": 9_000}
    c = _ctx(monkeypatch, clock)
    c.click(5, 5)
    clock["last"] = clock["now"] + 400
    clock["now"] += 800
    with pytest.raises(UserActive):
        c.click(6, 6)


def test_input_after_the_bots_last_click_pauses(monkeypatch):
    clock = {"now": 10_000, "last": 9_000}
    c = _ctx(monkeypatch, clock)
    c.click(5, 5)
    clock["last"] = 15_000
    with pytest.raises(UserActive):
        c.click(6, 6)
    assert c._mouse.clicks == 1


def test_tick_wrap():
    assert win.ms_between(0xFFFFFF00, 0x100) == 0x200
    assert win.ms_between(0x100, 0xFFFFFF00) == -0x200


def test_wait_idle_sleeps_until_quiet_then_accepts_clicks(monkeypatch):
    clock = {"now": 100_000, "last": 99_000}
    c = _ctx(monkeypatch, clock)
    monkeypatch.setattr(c, "sleep", lambda ms: clock.__setitem__("now", clock["now"] + ms))
    c.wait_idle(300)
    assert clock["now"] - clock["last"] >= 300_000
    c.click(5, 5)  # the old input no longer counts
    assert c._mouse.clicks == 1
