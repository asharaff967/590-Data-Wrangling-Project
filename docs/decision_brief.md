# Decision brief: backtesting earnings options strategies

**To:** a portfolio manager or quant researcher who backtests option strategies on single stocks
**From:** Group 2, FINTECH 590
**Question:** should you backtest on our earnings-aware options dataset instead of a ticker-joined, midpoint-filled one?

## Recommendation

**Yes, for single-stock earnings strategies.** Dating events by the announcement date alone, and filling at the midpoint, both give wrong answers on the data we tested. **Do not yet** use the dataset to compare before-open and after-close announcers by size, or to price trading costs for small stocks.

## What we found

We joined option quotes to verified earnings dates and times for 10 large S&P 500 stocks over 280 announcements (2018 to 2024).

1. **Implied volatility drops once the news is out.** For after-the-close announcers, 30 day at-the-money implied volatility falls from 43.5% to 35.0% (a median drop of 7.9 points). For before-the-open announcers it falls from 23.6% to 20.1% (3.1 points). It drops in 96% of events in both groups.
2. **The announcement date is often the wrong day.** After-the-close announcements are dated one day before the market can react. On that date the stock moves 1.8% on average, barely more than an ordinary day (1.6%). On the real reaction day it moves 6.1%, and the reaction day has the bigger move in 77% of the 112 after-the-close events. A backtest that dates the event by announcement date misses the move and the volatility drop.
3. **Midpoint fills understate costs.** Near-the-money options trade at a median bid-ask spread of 1.8% of price on an ordinary day for the after-the-close names, and 2.7% the day before the reaction. For the before-the-open names it is 4.6% on an ordinary day and 5.2% on the reaction day. Buying the day before and selling on the reaction day costs about 2.5% (after the close) to 5.1% (before the open) of the option premium more than a midpoint-fill backtest assumes.

The figure is in `docs/figures/so_what_earnings_options.png`.

## Why the dataset gets this right

Event timing comes from I/B/E/S, with Compustat dates agreeing on the day for all 280 quarters, and is cross-checked against the SEC filing and against an independent reading of the press release by an LLM (hand-checked on 30 releases: date 30 of 30, time of day 29 of 30). Companies are joined through dated identifier links, never by ticker alone, because tickers are reused and renamed (META was an ETF's ticker in 2021). Option quotes are filtered (near the money, positive bid, offer above bid), and missing data keep a status flag.

## What to be careful about

- **Small sample.** Ten large, very liquid stocks. Spreads for smaller names will be wider, so our cost numbers are a lower bound.
- **Sector overlap.** All four after-the-close names are tech. The point about which day applies to both groups. A comparison of the size of the effect between the groups does not hold yet.
- **Limited option window.** Quotes cover 10 trading days either side of each event, not every day, and 30 day implied volatility understates the jump in the nearest expiry.
- **Survivorship.** All ten are today's index members.
- **Licence.** The data derive from licensed WRDS sources and are for course use only.

## Next step

Run your strategy on a small subset (a few of the ten names) with event day 0 and bid-ask fills, and compare it with your current midpoint, announcement-date version. If the gap matters, widening the universe beyond ten stocks is a configuration change plus new data pulls. We have not done that yet.

Details: `docs/datasheet.md` and `docs/contracts/`.
