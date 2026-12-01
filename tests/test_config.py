import pytest

from taste_wrapped.cli import main
from taste_wrapped.config import ConfigError, load_config, parse_config

VALID = {
    "listenbrainz": {"username": "alice"},
    "letterboxd": {"username": "alice_films"},
    "timezone": "America/New_York",
    "language": "en",
    "roast_level": "savage",
    "visibility": "private",
    "report": {"hour": 8},
}


def test_valid_config():
    cfg = parse_config(VALID)
    assert cfg.listenbrainz_user == "alice"
    assert cfg.letterboxd_user == "alice_films"
    assert cfg.tz.key == "America/New_York"
    assert (cfg.language, cfg.roast_level, cfg.visibility, cfg.report_hour) == ("en", "savage", "private", 8)


def test_defaults():
    cfg = parse_config({"letterboxd": {"username": "bob"}, "timezone": "Asia/Shanghai"})
    assert cfg.listenbrainz_user is None
    assert (cfg.language, cfg.roast_level, cfg.visibility, cfg.report_hour) == ("zh", "default", "public", 9)


def test_all_problems_reported_together():
    with pytest.raises(ConfigError) as exc:
        parse_config({
            "listenbrainz": {"username": "has space"},
            "timezone": "Mars/Olympus",
            "language": "fr",
            "report": {"hour": 24},
        })
    text = "\n".join(exc.value.problems)
    assert len(exc.value.problems) == 4
    for key in ("listenbrainz.username", "timezone", "language", "report.hour"):
        assert key in text


def test_needs_a_source():
    with pytest.raises(ConfigError, match="at least one"):
        parse_config({"timezone": "UTC"})


@pytest.mark.parametrize("hour", [True, "9", -1, 9.5])
def test_bad_hour(hour):
    with pytest.raises(ConfigError, match="report.hour"):
        parse_config({**VALID, "report": {"hour": hour}})


def test_missing_and_invalid_files(tmp_path):
    with pytest.raises(ConfigError, match="not found"):
        load_config(tmp_path / "nope.yaml")
    bad = tmp_path / "bad.yaml"
    bad.write_text("listenbrainz: [unclosed", encoding="utf-8")
    with pytest.raises(ConfigError, match="not valid YAML"):
        load_config(bad)


def test_template_config_needs_a_username():
    """The shipped config.yaml is a blank template: the check must ask for a username."""
    with pytest.raises(ConfigError, match="at least one"):
        load_config("config.yaml")


def test_cli_check(tmp_path, capsys):
    path = tmp_path / "config.yaml"
    path.write_text("letterboxd:\n  username: bob\ntimezone: UTC\n", encoding="utf-8")
    assert main(["--config", str(path), "check"]) == 0
    assert "config OK" in capsys.readouterr().out
    assert main(["--config", str(tmp_path / "missing.yaml"), "check"]) == 1


def test_cli_planned_commands(capsys):
    assert main(["collect"]) == 2
    assert "not implemented yet" in capsys.readouterr().err
