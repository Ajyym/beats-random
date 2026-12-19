import argparse
import csv
import os
import shutil
import sys
from datetime import datetime
from pathlib import Path

from . import __version__, demo
from .engine import LAMPORTS, Costs, Replay, Tape
from .jupiter import Jupiter
from .record import Recorder
from .report import judge, render
from .store import SettingsMismatch, Store
from .strategy import StrategyError, load

EXAMPLE = Path(__file__).parent / "examples" / "momentum.py"


def positive(text):
    value = float(text)
    if not 0 < value < float("inf"):
        raise argparse.ArgumentTypeError("must be more than 0")
    return value


def not_negative(text):
    value = float(text)
    if not 0 <= value < float("inf"):
        raise argparse.ArgumentTypeError("can't be below 0")
    return value


def build_parser():
    p = argparse.ArgumentParser(prog="beats-random",
                                description="Does your Solana strategy beat random buying after all costs? Paper only.")
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="command", required=True)

    d = sub.add_parser("demo", help="try it now on made-up prices")
    d.add_argument("--db", default="demo.db")

    r = sub.add_parser("record", help="save real prices to your computer (stop with Ctrl+C)")
    r.add_argument("--db", default="prices.db")
    r.add_argument("--hours", type=positive, help="stop after this long")
    r.add_argument("--size", type=positive, default=0.1, help="SOL per trade (default 0.1)")
    r.add_argument("--max-hold", type=positive, default=60, help="longest a trade can last, in minutes (default 60)")
    r.add_argument("--buy-window", type=positive, default=120,
                   help="how long each coin can be bought, in minutes (default 120)")
    r.add_argument("--min-liquidity", type=not_negative, default=5000, help="skip coins with less, in dollars (default 5000)")

    t = sub.add_parser("test", help="test your strategy on a recording")
    t.add_argument("strategy", help="your strategy file")
    t.add_argument("--db", default="prices.db")
    t.add_argument("--max-hold", type=positive, help="longest a trade can last, in minutes")
    t.add_argument("--traders", type=int, default=1000, help="how many random traders (default 1000)")
    t.add_argument("--priority-fee", type=not_negative, default=0.0001, help="SOL per transaction (default 0.0001)")
    t.add_argument("--keep-accounts", action="store_true", help="you don't close token accounts, so rent is lost")
    t.add_argument("--save-trades", metavar="FILE", help="write every trade to a CSV file")
    return p


def test(a):
    if not Path(a.db).is_file():
        raise ValueError(f"There is no recording called {a.db}. Run `beats-random record` first, or `beats-random demo`.")
    if a.traders < 100:
        raise ValueError("Use at least 100 random traders.")
    strategy, store = load(a.strategy), Store(a.db)
    try:
        tape = Tape.load(store)
        costs = Costs(priority=round(a.priority_fee * LAMPORTS), get_rent_back=not a.keep_accounts)
        replay = Replay(tape, strategy, costs, a.max_hold)
        if not any(replay.pools):
            raise ValueError("The recording is still too short: every trade needs time to finish. Keep recording.")
        trades, orders = replay.run()
        totals = replay.random_totals(orders, a.traders)
        tries = store.count_try(strategy.digest, strategy.name)
    finally:
        store.close()
    if a.save_trades:
        with open(a.save_trades, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["coin", "mint", "opened", "closed", "profit_sol", "could_not_sell"])
            for x in trades:
                w.writerow([x.symbol, x.mint, datetime.fromtimestamp(x.opened).isoformat(" ", "seconds"),
                            datetime.fromtimestamp(x.closed).isoformat(" ", "seconds"),
                            f"{x.pnl / LAMPORTS:.6f}", x.lost_all])
    print(render(strategy.name, judge(trades, totals), tape, a.traders, tries, replay.max_hold))


def record(a):
    store = Store(a.db)
    source = Jupiter(os.environ.get("JUPITER_API_KEY"))
    try:
        rec = Recorder(store, source, round(a.size * LAMPORTS), a.max_hold, a.buy_window, a.min_liquidity)
        print(f"Saving prices for up to {rec.limit} coins a minute in {a.db}. Powered by Jupiter. Stop with Ctrl+C.")
        if source.gap > 2:
            print("Set JUPITER_API_KEY to a free key from developers.jup.ag to watch 25 coins.")
        rec.run(a.hours)
    except KeyboardInterrupt:
        print("\nStopped. Everything up to the last finished minute is saved.")
    finally:
        store.close()


def run_demo(a):
    mine = Path("my_strategy.py")
    if not mine.exists():
        shutil.copyfile(EXAMPLE, mine)
        print("Made my_strategy.py for you to change.")
    if not Path(a.db).exists():
        store = Store(a.db)
        demo.make(store)
        store.close()
    print("These prices are made up and pure luck, so no strategy should pass.\n")
    test(build_parser().parse_args(["test", str(mine), "--db", a.db]))


def main(argv=None):
    a = build_parser().parse_args(argv)
    try:
        {"demo": run_demo, "record": record, "test": test}[a.command](a)
    except SettingsMismatch as e:
        print(f"This file was recorded with a different {e}. Use a new file with --db.", file=sys.stderr)
        return 1
    except (StrategyError, ValueError) as e:
        print(e, file=sys.stderr)
        return 1
    return 0
