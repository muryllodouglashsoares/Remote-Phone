def test_panel_is_served_without_cache(anon):
    res = anon.get("/")
    assert res.status_code == 200 and "Phone Remote" in res.text
    assert res.headers["cache-control"] == "no-cache"


def test_panel_contains_no_secrets(anon, config):
    assert config.token not in anon.get("/").text
