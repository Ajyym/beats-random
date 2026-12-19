import shutil
from pathlib import Path

import pytest

from beats_random.cli import main

EXAMPLES = Path(__file__).parent.parent / "beats_random" / "examples"


@pytest.fixture(scope="module")
def demo_db(tmp_path_factory):
    from beats_random import demo
    from beats_random.store import Store
    path = tmp_path_factory.mktemp("d") / "demo.db"
    s = Store(path)
    demo.make(s)
    s.close()
    return path


@pytest.fixture
def db(demo_db, tmp_path):
    return shutil.copy(demo_db, tmp_path / "demo.db")


@pytest.mark.parametrize("name", ["momentum.py", "dip.py"])
def test_examples_run_and_luck_does_not_pass(db, capsys, name):
    assert main(["test", str(EXAMPLES / name), "--db", str(db)]) == 0
    out = capsys.readouterr().out
    assert "Verdict: NOT" in out and "   0 trades in" not in out


def test_demo_makes_a_strategy_file_and_keeps_your_changes(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    assert main(["demo"]) == 0
    mine = tmp_path / "my_strategy.py"
    mine.write_text(mine.read_text().replace("Momentum", "Changed"))
    assert main(["demo"]) == 0
    out = capsys.readouterr().out
    assert "Strategy: Changed" in out and "2 different versions" in out


def test_saves_trades(db, tmp_path, capsys):
    out = tmp_path / "t.csv"
    assert main(["test", str(EXAMPLES / "dip.py"), "--db", str(db), "--save-trades", str(out)]) == 0
    assert out.read_text().startswith("coin,mint,opened,closed,profit_sol,could_not_sell\nDEMO")


@pytest.mark.parametrize("code, message", [
    (None, "There is no file"), ("x = (", "SyntaxError"), ("def buy(c): return 1", "function called sell"),
    ("def buy(c): return c.nope\ndef sell(c, t): return 1", "AttributeError"),
])
def test_problems_are_explained(db, tmp_path, capsys, code, message):
    f = tmp_path / "s.py"
    if code:
        f.write_text(code)
    assert main(["test", str(f), "--db", str(db)]) == 1
    assert message in capsys.readouterr().err


def test_missing_recording_is_explained_and_not_created(tmp_path, capsys):
    db = tmp_path / "none.db"
    assert main(["test", str(EXAMPLES / "dip.py"), "--db", str(db)]) == 1
    assert "no recording" in capsys.readouterr().err and not db.exists()


def test_recording_too_short(tmp_path, capsys):
    from beats_random import demo
    from beats_random.store import Store
    s = Store(tmp_path / "s.db")
    demo.make(s, hours=0.2)
    s.close()
    assert main(["test", str(EXAMPLES / "dip.py"), "--db", str(tmp_path / "s.db")]) == 1
    assert "too short" in capsys.readouterr().err
