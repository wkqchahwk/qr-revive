import json

import pytest
from benchmarks.synthetic import PAYLOADS, degrade, render

from qr_revive import cli
from qr_revive.imageio import imwrite


def test_open_url_scheme_guard(monkeypatch):
    opened = []
    monkeypatch.setattr(cli.webbrowser, "open", lambda u: opened.append(u) or True)
    assert cli.open_url("https://example.com/a?b=1") is True
    assert cli.open_url("http://example.com") is True
    assert cli.open_url("javascript:alert(1)") is False
    assert cli.open_url("file:///etc/passwd") is False
    assert cli.open_url(None) is False
    assert opened == ["https://example.com/a?b=1", "http://example.com"]


def test_cli_json_recovery(tmp_path, capsys):
    url = PAYLOADS[1]
    img, _n, _v = render(url)
    deg = degrade(img, 2.6, 0.25, seed=1)
    p = tmp_path / "unicodé-photo.png"
    assert imwrite(p, deg)
    rc = cli.main([str(p), "--json"])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out[0]["ok"] and out[0]["text"] == url
    assert out[0]["stage"]


def test_cli_open_flag(tmp_path, monkeypatch, capsys):
    url = PAYLOADS[1]
    img, _n, _v = render(url)
    deg = degrade(img, 2.6, 0.25, seed=1)
    p = tmp_path / "qr.png"
    imwrite(p, deg)
    calls = []
    monkeypatch.setattr(cli, "open_url", lambda t, allow=None: calls.append(t) or True)
    rc = cli.main([str(p), "--open"])
    assert rc == 0
    assert calls == [url]
    assert "opened in browser" in capsys.readouterr().out


def test_cli_clipboard_empty(monkeypatch, capsys):
    monkeypatch.setattr(cli, "grab_clipboard", lambda: None)
    rc = cli.main(["--clipboard"])
    assert rc == 2
    assert "clipboard" in capsys.readouterr().out


def test_cli_requires_input(capsys):
    with pytest.raises(SystemExit):
        cli.main([])
