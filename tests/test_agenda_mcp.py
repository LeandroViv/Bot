


def test_presence_reports_each_credential_independently(monkeypatch):
    """One missing var disables settling with no other symptom, so `presence()`
    has to say which one is missing without ever exposing the value."""
    from agenda_mcp import okx_facilitator

    monkeypatch.setenv("OKX_API_KEY", "k")
    monkeypatch.delenv("OKX_SECRET_KEY", raising=False)
    monkeypatch.setenv("OKX_PASSPHRASE", "p")

    got = okx_facilitator.presence()
    assert got == {
        "OKX_API_KEY": True,
        "OKX_SECRET_KEY": False,
        "OKX_PASSPHRASE": True,
    }
    assert okx_facilitator.configured() is False


def test_presence_treats_blank_as_missing(monkeypatch):
    """A var set to spaces is effectively unset; Render can store it that way."""
    from agenda_mcp import okx_facilitator

    for key in ("OKX_API_KEY", "OKX_SECRET_KEY", "OKX_PASSPHRASE"):
        monkeypatch.setenv(key, "   ")
    assert okx_facilitator.presence() == {
        "OKX_API_KEY": False,
        "OKX_SECRET_KEY": False,
        "OKX_PASSPHRASE": False,
    }


def test_describe_exposes_presence_without_values(monkeypatch):
    from agenda_mcp import x402

    monkeypatch.setenv("OKX_API_KEY", "secreto")
    monkeypatch.setenv("OKX_SECRET_KEY", "secreto2")
    monkeypatch.setenv("OKX_PASSPHRASE", "secreto3")

    d = x402.describe()
    assert d["credentialsPresent"] == {
        "OKX_API_KEY": True,
        "OKX_SECRET_KEY": True,
        "OKX_PASSPHRASE": True,
    }
    assert "secreto" not in json.dumps(d)
