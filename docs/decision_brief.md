# Decision brief: backtesting earnings options strategies

**To:** a portfolio manager or quant researcher who backtests option strategies on single stocks
**From:** Group 2, FINTECH 590
**Question:** should you backtest on our earnings-aware options dataset instead of a ticker-joined, midpoint-filled one?

## Recommendation

**Yes, for single-stock earnings strategies.** On our data, a naive backtest of an after-the-close earnings trade shows a profit. Dated on the right day and filled at real bid and offer prices, the same trade loses money. **Do not yet** use the dataset to compare before-open and after-close announcers by size, to price trading costs for small stocks, or to treat the straddle result below as a strategy to trade.

## What we found

We joined option quotes to verified earnings dates and times for 10 large S&P 500 stocks over 280 announcements (2018 to 2024).

1. **Implied volatility drops once the news is out.** For after-the-close announcers, 30 day at-the-money implied volatility falls from 43.5% to 35.0% (median drop 7.9 points). For before-the-open announcers it falls from 23.6% to 20.1% (3.1 points). It drops in 96% of events in both groups.
2. **The announcement date is often the wrong day.** After-the-close announcements are dated one day before the market can react. On that date the stock moves 1.8% on average, barely more than an ordinary day (1.6%). On the real reaction day it moves 6.1%, and the reaction day has the bigger move in 77% of the 112 after-the-close events.
3. **Midpoint fills understate costs.** Buying the day before and selling on the reaction day costs about 2.5% (after the close) to 5.1% (before the open) of the option premium more than a midpoint-fill backtest assumes.
4. **Together they flip the answer.** We sold the at-the-money straddle at the day -1 close and bought it back at the day 0 close, following the same two contracts. Mean profit per event, as a share of the premium:

| | After the close, naive date | After the close, correct date | Before the open |
| --- | --- | --- | --- |
| Midpoint fills | +3.2% | -0.9% | +4.3% |
| Real fills (sell at the bid, buy at the offer) | +1.4% | -3.2% | 0.0% |

The naive version never holds the trade through the news, so it shows a small gain and hides the large losses. Dated correctly, the median event wins (+11.8%), but big moves lose several times the premium (worst event -250%, META in Q4 2021). The bid-ask spread takes 2.4 points of premium for after-the-close names and 4.3 points for before-the-open names, which is the whole gross edge for the latter. The straddle also usually prices a bigger move than happens: the day 0 move beats the implied move in only 37% (after the close) and 25% (before the open) of events, but the misses are large.

Figures: `docs/figures/so_what_earnings_options.png` and `docs/figures/trade_*.png`.

## Why the dataset gets this right

Event timing comes from I/B/E/S, with Compustat dates agreeing on the day for all 280 quarters, and is cross-checked against the SEC filing and an independent LLM reading of the press release (hand-checked on 30 releases: date 30 of 30, time of day 29 of 30). Companies are joined through dated identifier links, never by ticker alone: META was an ETF's ticker in 2021, and a ticker join finds only 11 of META's 28 events. The straddle is followed by contract, so it does not disappear from the data after a big move. Missing data keep a status flag.

## What to be careful about

- **One strategy, one pair of contracts.** One at-the-money straddle per event, closing quotes, no hedging or margin. It shows what dating and fills do, not a recommended trade.
- **Small sample.** Ten large, very liquid stocks. Spreads for smaller names will be wider, so our cost numbers are a lower bound.
- **Sector overlap.** All four after-the-close names are tech. The point about which day applies to both groups. A comparison of the size of the effect does not hold yet.
- **Limited option window.** Quotes cover 10 trading days either side of each event, not every day.
- **Survivorship and licence.** All ten stocks are today's index members. The data derive from licensed WRDS sources and are for course use only.

## Next step

Run your own strategy on a few of the ten names, once with the announcement date and midpoint fills and once with event day 0 and bid-ask fills, and compare. If the gap matters to you, widening the universe beyond ten stocks is a configuration change plus new data pulls. We have not done that yet.

Details: `docs/datasheet.md` and `docs/contracts/`.
