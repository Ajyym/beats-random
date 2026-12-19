"""Turn results into a plain answer."""

from collections import Counter
from dataclasses import dataclass
from statistics import median

from .engine import LAMPORTS

MIN_TRADES = 100
MUST_BEAT = 0.95


@dataclass(frozen=True)
class Result:
    trades: int
    coins: int
    lost_all: int
    total: int
    typical: float
    beat: float
    without_best: int
    best_symbol: str
    verdict: str
    checks: list


def judge(trades, totals):
    total = sum(t.pnl for t in trades)
    by_coin, symbols = Counter(), {}
    for t in trades:
        by_coin[t.mint] += t.pnl
        symbols[t.mint] = t.symbol
    best = max(by_coin, key=by_coin.get) if by_coin else None
    without = total - by_coin[best] if best else 0
    beat = sum((x < total) + 0.5 * (x == total) for x in totals) / len(totals) if totals else 0.0
    checks = [
        (f"At least {MIN_TRADES} trades", len(trades) >= MIN_TRADES),
        (f"Beats {MUST_BEAT:.0%} of random traders", beat > MUST_BEAT),
        ("Makes a profit after costs", total > 0),
        ("Still makes a profit without its best coin", without > 0),
    ]
    if not checks[0][1]:
        verdict = "NOT ENOUGH TRADES to say anything"
    elif all(ok for _, ok in checks):
        verdict = "BETTER THAN RANDOM on this recording"
    elif checks[1][1]:
        verdict = "NOT PROVEN: it beat random, but failed another check"
    else:
        verdict = "NOT better than random"
    return Result(len(trades), len(by_coin), sum(t.lost_all for t in trades), total,
                  median(totals) if totals else 0.0, beat, without, symbols.get(best, "-"), verdict, checks)


def money(lamports, sol_usd):
    sol = lamports / LAMPORTS
    text = f"{sol:+.4f} SOL"
    return text + (f" ({'-' if sol < 0 else '+'}${abs(sol * sol_usd):,.2f})" if sol_usd else "")


def render(name, r, tape, traders, tries, max_hold):
    usd, ts = tape.sol_usd, tape.ts
    steps = [b - a for a, b in zip(ts, ts[1:])]
    holes = [s for s in steps if s > 3 * tape.interval]
    hours = (ts[-1] - ts[0] - sum(holes)) / 3600 if ts else 0
    rows = [
        ("Your strategy", f"{money(r.total, usd)}   {r.trades} trades in {r.coins} coins"),
        ("Typical random trader", money(r.typical, usd)),
        ("You beat", f"{r.beat:.0%} of {traders:,} random traders"),
        ("Without your best coin", f"{money(r.without_best, usd)}   best was {r.best_symbol}"),
        ("Coins you couldn't sell", f"{r.lost_all}, counted as a total loss"),
    ]
    lines = [f"Strategy: {name}",
             f"Recording: {hours:.1f} hours, {len(tape.coins)} coins, {tape.size / LAMPORTS:g} SOL per trade, "
             f"held up to {max_hold:g} minutes", ""]
    lines += [f"  {k + ':':<26}{v}" for k, v in rows] + [""]
    lines += [f"  [{'x' if ok else ' '}] {text}" for text, ok in r.checks] + ["", f"Verdict: {r.verdict}", ""]
    notes = []
    if hours < 72:
        notes.append("Under 3 days of prices. One good or bad day can decide the whole result.")
    if holes:
        notes.append(f"{len(holes)} hole(s) in the recording. Nobody could trade across them.")
    if tries > 1:
        notes.append(f"You have tested {tries} different versions on this recording. Even if none of them work, "
                     f"the chance that at least one beats 95% by luck is up to {1 - MUST_BEAT ** tries:.0%}. "
                     "Check a winner on a new recording.")
    notes.append("If a coin went up a lot, its sale price is an estimate on the low side.")
    return "\n".join(lines + ["Notes:"] + [f"  - {n}" for n in notes])
