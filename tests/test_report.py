from beats_random.engine import Trade
from beats_random.report import judge, money


def trades(pnls, mint=None):
    return [Trade(mint or f"m{i}", "S", 0, 1, 1, p, False) for i, p in enumerate(pnls)]


def test_too_few_trades_never_gets_a_yes():
    assert judge(trades([100] * 99), [0] * 100).verdict.startswith("NOT ENOUGH")


def test_all_checks_passed():
    assert judge(trades([100] * 100), [0] * 100).verdict.startswith("BETTER")


def test_one_lucky_coin_does_not_pass():
    r = judge(trades([-1] * 120 + [10_000]), [0] * 100)
    assert r.total > 0 and r.without_best == -120 and r.verdict.startswith("NOT PROVEN")


def test_best_coin_means_all_its_trades():
    r = judge(trades([50] * 100, mint="same") + trades([-1] * 100), [0] * 100)
    assert r.without_best == -100


def test_losing_less_than_random_is_not_a_pass():
    assert judge(trades([-1] * 100), [-5000] * 100).verdict.startswith("NOT PROVEN")


def test_ties_count_half():
    assert judge(trades([0] * 100), [0] * 100).beat == 0.5


def test_no_trades():
    r = judge([], [0] * 100)
    assert r.trades == 0 and r.verdict.startswith("NOT ENOUGH")


def test_money():
    assert money(-1_000_000_000, 60.0) == "-1.0000 SOL (-$60.00)" and money(500_000_000, None) == "+0.5000 SOL"
