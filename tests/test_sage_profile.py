import json
from pathlib import Path

from gramlot_git_app.revision import SHA
from gramlot_git_app.subscriptions import read_config


def test_sage_inventory():
    root = Path(__file__).parents[1] / "deploy" / "sage"
    hosts = read_config(root / "sage.json", "sage")
    rows = json.loads((root / "inventory.json").read_text())
    assert len(rows) == 7
    assert {row["full_name"] for row in rows} == {
        "gramlot-org/gramlot",
        "asqueel-org/asqueel",
        "kajenn-org/kajenn",
        "genro-org/genro-bag",
        "genro-org/genro-builders",
        "genro-org/genro-toolbox",
        "genro-org/genro-routes",
    }
    assert set(hosts) == {"https://api.github.com"}
    assert len(hosts["https://api.github.com"]) == len(rows)
    for row in rows:
        assert row["external_id"].isdecimal()
        assert hosts[row["host"]][row["external_id"]] == row["full_name"]
        assert row["ref"] == "refs/heads/main"
        assert SHA.fullmatch(row["sha"]) and int(row["sha"], 16)
