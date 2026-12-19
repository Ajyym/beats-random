"""Buy a sharp drop and hope it bounces. Sell when it falls back from its best point."""

NAME = "Buy the dip"


def buy(coin):
    return coin.change(5) < -0.10 and coin.liquidity > 10_000


def sell(coin, trade):
    return trade.profit < trade.best - 0.10 or trade.minutes > 30
