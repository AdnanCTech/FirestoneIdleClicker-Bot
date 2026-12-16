import pytest

from firestone_clicker import config


def test_defaults_when_missing(tmp_path):
    c = config.load(tmp_path / "nope.toml")
    assert c.delay_s == 60 and all(c.features.values()) and c.guardian_train_target == 1
    assert len(c.ptree) == 20 and all(c.ptree.values())


def test_override(tmp_path):
    (tmp_path / "s.toml").write_text(
        "delay_s = 5\n[features]\nresearch = false\n[guardian]\ntrain_target = 3\n"
    )
    c = config.load(tmp_path / "s.toml")
    assert c.delay_s == 5 and c.features["research"] is False and c.guardian_train_target == 3


def test_rejects_bad_train_target(tmp_path):
    (tmp_path / "s.toml").write_text("[guardian]\ntrain_target = 7\n")
    with pytest.raises(ValueError):
        config.load(tmp_path / "s.toml")


def test_arena_opponent_range(tmp_path):
    from firestone_clicker import config

    p = tmp_path / "s.toml"
    p.write_text("[arena]\nopponent = 2\n", encoding="utf-8")
    assert config.load(p).arena_opponent == 2
    p.write_text("[arena]\nopponent = 4\n", encoding="utf-8")
    try:
        config.load(p)
    except ValueError:
        pass
    else:
        raise AssertionError("opponent 4 accepted")


def test_arena_run_at_hours(tmp_path):
    from firestone_clicker import config

    p = tmp_path / "s.toml"
    p.write_text("[arena]\nrun_at = [1, 13]\n", encoding="utf-8")
    assert config.load(p).arena_run_at == [1, 13]
    p.write_text("[arena]\nrun_at = [24]\n", encoding="utf-8")
    try:
        config.load(p)
    except ValueError:
        pass
    else:
        raise AssertionError("hour 24 accepted")


def test_every_h_for_loot_and_engineer(tmp_path):
    p = tmp_path / "settings.toml"
    p.write_text("[campaign_loot]\nevery_h = 8\n[engineer]\nevery_h = 6\n", encoding="utf-8")
    cfg = config.load(p)
    assert cfg.campaign_loot_every_h == 8 and cfg.engineer_every_h == 6
    p.write_text("[engineer]\nevery_h = 0\n", encoding="utf-8")
    with pytest.raises(ValueError):
        config.load(p)
    p.write_text("[engineer]\nbogus = 1\n", encoding="utf-8")
    with pytest.raises(ValueError):
        config.load(p)


def test_old_run_at_on_loot_and_engineer_is_ignored(tmp_path, caplog):
    p = tmp_path / "settings.toml"
    p.write_text(
        "[campaign_loot]\nrun_at = [1, 7, 13, 19]\n[engineer]\nrun_at = [1, 7]\nevery_h = 8\n", encoding="utf-8"
    )
    cfg = config.load(p)
    assert cfg.campaign_loot_every_h == 6 and cfg.engineer_every_h == 8
    assert sum("run_at is no longer used" in r.message for r in caplog.records) == 2
