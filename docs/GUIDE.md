# How trading tests fool you

These are mistakes that make a losing strategy look like a winner. Each one is easy to make, and this tool was built around them.

## 1. Buying at one price source and selling at another

If the buy price comes from a chart and the sell price from a real quote, the gap between the two shows up as profit or loss. It can decide every trade in your test.

**Do this:** take both sides from the same source, and make it a price you could really trade at.

## 2. Forgetting small costs

A $5 trade can be right about the coin and still lose. Pool fees, network fees, priority fees and the account deposit all come out of it.

**Do this:** count every cost on both sides. A coin whose price doesn't move should show a loss.

## 3. Comparing with zero instead of luck

In a rising market, almost any rule makes money. In a falling one, almost any rule loses. "I made 20%" means little until you know what random buying made at the same moments.

**Do this:** compare with many random traders. One random trader proves very little, because it can be lucky too.

## 4. One coin doing all the work

A hundred trades can show a nice profit because a single coin went up 50 times. You can't plan on finding that coin again.

**Do this:** remove your best coin and look again. If the profit is gone, you found a lucky coin, not a strategy.

## 5. Dead coins that disappear

Coins that crash drop off the lists, and then out of your data. What's left looks safer than it was.

**Do this:** once you start watching a coin, keep watching it. If it can't be sold, count the whole trade as lost.

## 6. Buying at the price that gave the signal

By the time you see a jump, the price has moved. A test that fills at the signal price is trading in the past.

**Do this:** fill at the next price, not the current one.

## 7. Trying until something works

Test 20 useless versions and there's about a 64% chance that at least one beats 95% of random traders by luck. That one is the version you'll be tempted to keep.

**Do this:** count your tries. When something passes, test it once more on a new recording, without changing it.

## 8. One good afternoon

A few hours of prices is one market mood. A strategy that worked on Tuesday may only have worked because of Tuesday.

**Do this:** record on different days, and don't trust a result from one of them.

## 9. Missing data that counts as "fine"

If the safety check didn't answer, many bots buy anyway. Those are often the worst coins.

**Do this:** treat unknown as no.

## If your strategy passes

1. Make a new recording and test the same file again.
2. Try a higher `--priority-fee`. A real edge should survive it.
3. Remember that a quote isn't a filled order. Real trading will be worse than the test.
