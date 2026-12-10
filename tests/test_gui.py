import pytest


def test_gui_smoke():
    tk = pytest.importorskip("tkinter")
    try:
        root = tk.Tk()
    except Exception as exc:  # pragma: no cover - headless CI
        pytest.skip(f"no display: {exc}")
    root.withdraw()
    from qr_revive.gui import App

    app = App(root)
    root.update()
    assert str(app.btn["state"]) == "disabled"
    root.destroy()
