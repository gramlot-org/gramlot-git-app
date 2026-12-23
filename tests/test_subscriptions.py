import pytest
from gramlot_git_app import subscriptions as sub


def test_selections(tmp_path):
    data = {
        "git_host": {"a": {"url": "https://a/"}, "b": {"url": "https://b"}},
        "organization": {"org": {}, "other": {}},
        "repository": {
            name: dict(
                git_host_id=host, github_id=number, full_name=org + "/" + name, organization_id=org
            )
            for name, host, number, org in [
                ("one", "a", "1", "org"),
                ("two", "a", "2", "other"),
                ("three", "b", "1", "org"),
            ]
        },
    }
    items = sub.inventory(data)
    one, two, three = items
    personal = tmp_path / "personal.json"
    sage = tmp_path / "sage.json"
    assert sub.checked(items, {}, personal=False) == ""
    assert sub.checked(items, {}, personal=True) == ",".join(items)
    sub.save_config(personal, items, one, profile="personal")
    sub.save_config(sage, items, three, profile="sage")
    with pytest.raises(ValueError):
        sub.read_config(personal, "sage")
    with pytest.raises(ValueError):
        sub.save_config(sage, items, "invalid", profile="sage")
    sub.save_config(personal, {two: items[two]}, two, profile="personal", partial=True)
    config = sub.read_config(personal, "personal")
    assert sub.checked(items, config, personal=True) == one + "," + two
    assert sub.checked(items, sub.read_config(sage, "sage"), personal=False) == three
    assert set(sub.project(data, items, one)["repository"]) == {"one"}
    assert len(data["repository"]) == 3
    sub.save_config(personal, items, "", profile="personal")
    assert sub.checked(items, sub.read_config(personal, "personal"), personal=True) == ""
