import pytest
from conftest import blank, paint

from firestone_clicker import atlas, startup, win
from firestone_clicker.ctx import FakeCtx, WindowNotReady

CLAIM = (833, 856, 1086, 937)  # Offline progress Claim, live 2026-11-20


def _offline():
    s = blank()
    paint(s, atlas.OFFLINE_OPEN.rect, 0xDCC0A5)
    paint(s, CLAIM, 0x0AA008)
    paint(s, (920, 880, 1000, 910), 0xFFFFFF)
    return s


def _settings():
    s = blank()
    paint(s, atlas.MM_SETTINGS_OPEN.rect, 0x285483)
    return s


def _claims(c):
    return [p for p in c.clicks if CLAIM[0] <= p[0] <= CLAIM[2] and CLAIM[1] <= p[1] <= CLAIM[3]]


def test_settle_claims_offline_progress_then_reaches_main():
    # Claim -> main screen, big X -> settings window (proof of main), settings X -> main
    c = FakeCtx([_offline(), blank(), _settings(), blank()])
    assert startup.settle(c) is True
    assert len(_claims(c)) == 1
    assert "startup: offline progress claimed" in c.logs


def test_settle_without_popup_does_not_click_claim():
    c = FakeCtx([blank(), _settings(), blank()])
    assert startup.settle(c) is True
    assert not _claims(c)


def test_settle_ignores_a_green_button_without_the_popup():
    s = blank()
    paint(s, CLAIM, 0x0AA008)
    c = FakeCtx([s] * 3)
    startup.settle(c)
    assert not _claims(c)


def test_settle_gives_up_when_main_is_never_reached():
    c = FakeCtx([blank()])
    assert startup.settle(c) is False
    assert c.saved == ["diag/startup_stuck.png"]


def _window(monkeypatch, hwnds, launch_result=True):
    """A Window whose game window is found per `hwnds` (one entry per lookup; the last repeats)."""
    seq = list(hwnds)
    launched = []
    monkeypatch.setattr(win, "find_game_window", lambda: seq.pop(0) if len(seq) > 1 else seq[0])
    monkeypatch.setattr(win, "is_foreground", lambda hwnd: True)
    monkeypatch.setattr(startup, "launch", lambda ctx, wait_s: launched.append(wait_s) or launch_result)
    return startup.Window(FakeCtx([blank()]), 30), launched


def test_window_present_is_ok_without_a_launch(monkeypatch):
    w, launched = _window(monkeypatch, [7])
    assert w.ok() is True and launched == []


def test_window_gone_starts_the_game_again(monkeypatch):
    w, launched = _window(monkeypatch, [None, 7])
    assert w.ok() is True and launched == [30]


def test_a_failed_launch_is_retried_next_cycle_up_to_three_times(monkeypatch):
    w, launched = _window(monkeypatch, [None], launch_result=False)
    for _ in range(3):
        with pytest.raises(WindowNotReady):
            w.ok()
    assert w.ok() is False and len(launched) == 3


def test_window_not_in_front_is_retried_not_given_up(monkeypatch):
    w, launched = _window(monkeypatch, [7])
    monkeypatch.setattr(win, "is_foreground", lambda hwnd: False)
    monkeypatch.setattr(win, "activate", lambda hwnd: None)
    monkeypatch.setattr(win, "foreground_desc", lambda: "'RustDesk' (rustdesk.exe, elevated: yes)")
    with pytest.raises(WindowNotReady, match="in front: 'RustDesk'"):
        w.ok()
    assert launched == []
    assert w.ctx.clicks == [(atlas.GAME_CAPTION.x, atlas.GAME_CAPTION.y)]


def test_refused_focus_is_taken_by_a_title_bar_click(monkeypatch):
    w, _ = _window(monkeypatch, [7])
    monkeypatch.setattr(win, "is_foreground", lambda hwnd: bool(w.ctx.clicks))
    monkeypatch.setattr(win, "activate", lambda hwnd: None)
    monkeypatch.setattr(win, "foreground_desc", lambda: "'Notepad'")
    assert w.ok() is True
    assert w.ctx.clicks == [(atlas.GAME_CAPTION.x, atlas.GAME_CAPTION.y)]
    assert any("title-bar click (was 'Notepad')" in m for m in w.ctx.logs)


def test_window_already_in_front_is_not_clicked(monkeypatch):
    w, _ = _window(monkeypatch, [7])
    assert w.ok() is True and w.ctx.clicks == []


def test_window_is_fitted_every_check_before_the_focus_click(monkeypatch):
    w, _ = _window(monkeypatch, [7])
    order = []
    w.ctx.fit = lambda hwnd: order.append(("fit", hwnd))
    w.ctx.click = lambda x, y: order.append(("click", x, y))
    monkeypatch.setattr(win, "is_foreground", lambda hwnd: len(order) > 1)
    monkeypatch.setattr(win, "activate", lambda hwnd: None)
    monkeypatch.setattr(win, "foreground_desc", lambda: "'Task Manager'")
    assert w.ok() is True
    assert order == [("fit", 7), ("click", atlas.GAME_CAPTION.x, atlas.GAME_CAPTION.y)]


def test_window_that_cannot_be_maximized_is_retried_next_cycle(monkeypatch):
    w, launched = _window(monkeypatch, [7])

    def bad(hwnd):
        raise win.BadWindow("client is 1280x700")

    w.ctx.fit = bad
    with pytest.raises(WindowNotReady, match="cannot be maximized: client is 1280x700"):
        w.ok()
    assert launched == []


def test_window_stops_after_three_starts_in_a_row(monkeypatch):
    # Every check finds the game gone, even though each launch brought a window up.
    seq = [None, 7] * 3 + [None]
    w, launched = _window(monkeypatch, seq)
    assert [w.ok() for _ in range(4)] == [True, True, True, False]
    assert len(launched) == 3


def test_a_surviving_window_resets_the_launch_count(monkeypatch):
    w, launched = _window(monkeypatch, [None, 7, 7, None, 7, 7, None, 7, 7, None, 7])
    assert [w.ok() for _ in range(7)] == [True] * 7
    assert len(launched) == 4


def test_launch_reports_a_missing_epic_launcher(monkeypatch):
    def boom():
        raise OSError("no application is associated")

    monkeypatch.setattr(win, "launch_game", boom)
    c = FakeCtx([blank()])
    assert startup.launch(c, 30) is False
    assert any("could not start the game" in m for m in c.logs)
