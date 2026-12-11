"""The MVP page renders and handles input safely. No network: with no key, the button shows a plain message."""

from pathlib import Path

from streamlit.testing.v1 import AppTest

from mvp.logic import advisor

ROOT = Path(__file__).resolve().parents[1]
APP = str(ROOT / "mvp" / "app" / "mvp_app.py")


def _run() -> AppTest:
    return AppTest.from_file(APP, default_timeout=60).run()


def test_page_has_note_box_button_and_the_independence_line():
    at = _run()
    assert not at.exception
    assert at.text_area[0].value.startswith("Sofa deep clean")  # a short example note
    assert [b.label for b in at.button] == ["Make my plan"]
    texts = " ".join(c.value for c in at.caption) + " ".join(m.value for m in at.markdown)
    assert "An independent prototype, not affiliated with Urban Company" in texts
    assert "never book anything and never contact anyone" in texts
    assert not at.text_input  # no login or email field


def test_empty_note_and_missing_key_show_plain_messages(tmp_path, monkeypatch):
    monkeypatch.delenv("CLAUDE_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setattr(advisor, "LOG_DIR", tmp_path)  # keep test runs out of the real logs and daily count
    monkeypatch.setattr(advisor, "_default_limit", advisor.DailyLimit(tmp_path / "count.json", 50))
    at = _run()
    at.text_area[0].set_value("   ").run()
    at.button[0].click().run()
    assert not at.exception and any("short note" in w.value for w in at.warning)
    at.text_area[0].set_value("Sofa deep clean next month").run()
    at.button[0].click().run()
    assert not at.exception and any("API key" in w.value for w in at.warning)
