"""Buy coins that are already going up. Sell on a target, a stop or time."""

NAME = "Momentum"


def buy(coin):
    return coin.change(5) > 0.08 and coin.liquidity > 10_000


def sell(coin, trade):
    return trade.profit > 0.30 or trade.profit < -0.15 or trade.minutes > 20
