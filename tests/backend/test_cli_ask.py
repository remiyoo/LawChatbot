import importlib
from pathlib import Path

from typer.testing import CliRunner

from legalrag.cli import app


def test_ask_command_forwards_the_question(monkeypatch) -> None:
    calls: list[str] = []
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2]))
    ask_module = importlib.import_module("scripts.ask")
    monkeypatch.setattr(ask_module, "main", calls.append)

    result = CliRunner().invoke(app, ["ask", "What does this law require?"])

    assert result.exit_code == 0
    assert calls == ["What does this law require?"]
