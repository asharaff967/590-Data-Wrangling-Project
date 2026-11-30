"""The "so what" result: what happens to option prices and trading costs around earnings, and why
the time of day of the announcement decides which trading day that is.

    python -m src.options.so_what

Reads data/processed/options/option_event_window.csv. Writes:
    data/processed/options/so_what_summary.md    the headline numbers
    docs/figures/so_what_earnings_options.png    the figure for the presentation

Caveat written into the summary: in this pilot every AMC company is a tech name (AAPL, MSFT, META,
TSLA) and every BMO company is not, so the BMO vs AMC split is also a sector split.
"""
from __future__ import annotations

import pandas as pd

from ..common import config

AREA = "options"
FIG_PATH = config.ROOT / "docs" / "figures" / "so_what_earnings_options.png"
NORMAL_DAYS = range(-10, -5)  # days -10 to -6 stand in for an ordinary day before the event
COLORS = {"AMC": "#2a78d6", "BMO": "#eb6834"}  # categorical slots 1 and 2 of the reference palette
LABELS = {"AMC": "After the close (AMC)", "BMO": "Before the open (BMO)"}


def per_event(d: pd.DataFrame) -> pd.DataFrame:
    """One row per event with the numbers on day -1 (last close before the news) and day 0."""
    w = d.pivot_table(index=["permno", "period_end", "final_timing"], columns="rel_day",
                      values=["iv30", "ret", "med_rel_spread"])
    normal_spread = d[d["rel_day"].isin(NORMAL_DAYS)].groupby(["permno", "period_end"])["med_rel_spread"].median()
    out = pd.DataFrame({
        "iv_before": w[("iv30", -1)], "iv_after": w[("iv30", 0)],
        "absret_ann_day": w[("ret", -1)].abs(), "absret_day0": w[("ret", 0)].abs(),
        "spread_normal": normal_spread.reindex(w.index.droplevel(2)).values,
        "spread_before": w[("med_rel_spread", -1)], "spread_day0": w[("med_rel_spread", 0)],
    }).reset_index()
    out["iv_crush_pts"] = (out["iv_before"] - out["iv_after"]) * 100
    return out


def summarize(d: pd.DataFrame, security: pd.DataFrame) -> str:
    e = per_event(d)
    normal_absret = d[d["rel_day"].isin(NORMAL_DAYS)].groupby("final_timing")["ret"].apply(lambda x: x.abs().mean())
    lines = ["# So what: options around earnings", "",
             f"Events: {len(e)} ({e['permno'].nunique()} companies), trading days -10 to +10 around each.",
             "Day 0 is the first session that can react: the announcement day for BMO, the next day for AMC.", "",
             "## 1. Implied vol drops when the news is out, and the day it drops depends on the timing", "",
             "| Timing | Events | 30d IV on day -1 | 30d IV on day 0 | Median drop (vol pts) | Events with a drop |",
             "| --- | --- | --- | --- | --- | --- |"]
    for t, g in e.groupby("final_timing"):
        lines.append(f"| {t} | {len(g)} | {g['iv_before'].mean():.1%} | {g['iv_after'].mean():.1%} | "
                     f"{g['iv_crush_pts'].median():.1f} | {(g['iv_crush_pts'] > 0).mean():.0%} |")
    amc = e[e["final_timing"] == "AMC"]
    lines += ["", "## 2. What a backtest gets wrong if it ignores the time of day", "",
              "For AMC events the announcement date is day -1. A backtest that treats the announcement date "
              "as the event day looks one day too early:", "",
              f"* Mean absolute stock move on the announcement date: {amc['absret_ann_day'].mean():.2%}. "
              f"On the real reaction day (day 0): {amc['absret_day0'].mean():.2%}. "
              f"An ordinary day: {normal_absret.get('AMC', float('nan')):.2%}.",
              f"* The reaction day has the bigger move in {(amc['absret_day0'] > amc['absret_ann_day']).mean():.0%} "
              f"of {len(amc)} AMC events.",
              f"* 30 day IV is still {amc['iv_before'].mean():.1%} at the close of the announcement date and "
              f"only falls to {amc['iv_after'].mean():.1%} the next day. A short-vol trade closed on the "
              "announcement date would show none of the drop it is meant to capture.", "",
              "## 3. Midpoint fills understate the cost, most of all right before the news", "",
              "Median relative bid-ask spread, (offer - bid) / mid, of near-the-money options "
              "(|delta| 0.40 to 0.60, 7 to 60 days to expiry). A midpoint fill misses half of it on every trade.", "",
              "| Timing | Ordinary day (-10 to -6) | Day -1 | Day 0 | Round trip -1 to 0, share of premium |",
              "| --- | --- | --- | --- | --- |"]
    for t, g in e.groupby("final_timing"):
        rt = (g["spread_before"] / 2 + g["spread_day0"] / 2).median()
        lines.append(f"| {t} | {g['spread_normal'].median():.2%} | {g['spread_before'].median():.2%} | "
                     f"{g['spread_day0'].median():.2%} | {rt:.2%} |")
    lines += ["", "Round trip: buy at the offer at the day -1 close and sell at the bid on day 0, which costs "
              "half the spread on each side compared with two midpoint fills.", "",
              "## By company", "", "| Ticker | Timing | Events | Median IV drop (vol pts) | Mean abs move day 0 | "
              "Median spread day -1 |", "| --- | --- | --- | --- | --- | --- |"]
    by = e.merge(security[["permno", "pilot_ticker"]], on="permno")
    for (tic, t), g in by.groupby(["pilot_ticker", "final_timing"]):
        lines.append(f"| {tic} | {t} | {len(g)} | {g['iv_crush_pts'].median():.1f} | "
                     f"{g['absret_day0'].mean():.2%} | {g['spread_before'].median():.2%} |")
    lines += ["", "## Caveats", "",
              "* Every AMC company here is a tech name (AAPL, MSFT, META, TSLA) and every BMO company is not, "
              "so BMO vs AMC is also a sector split. The timing point (which day) does not depend on this; "
              "the size comparison between the two groups does.",
              "* 10 large, liquid stocks. Spreads for smaller S&P 500 names will be wider.",
              "* 30 day standardized IV blends the event into a month, so the drop understates the move in "
              "the front expiry."]
    return "\n".join(lines) + "\n"


def figure(d: pd.DataFrame, path=FIG_PATH) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    g = d.groupby(["final_timing", "rel_day"]).agg(
        iv=("iv30", "mean"), absret=("ret", lambda x: x.abs().mean()), spread=("med_rel_spread", "median"))
    panels = [("iv", "30 day at-the-money implied vol", 100, "%", 0),
              ("absret", "Mean absolute stock move", 100, "%", 0),
              ("spread", "Median option bid-ask spread / mid", 100, "%", 1)]
    fig, axes = plt.subplots(1, 3, figsize=(13, 4.2), dpi=200)
    for ax, (col, title, scale, unit, dec) in zip(axes, panels):
        for t in ["AMC", "BMO"]:
            s = g.loc[t, col] * scale
            ax.plot(s.index, s.values, color=COLORS[t], lw=2, marker="o", ms=3.5, label=LABELS[t])
            ax.annotate(f"{s.loc[0]:.1f}{unit}", (0, s.loc[0]), textcoords="offset points", xytext=(6, -2),
                        fontsize=8, color="#52514e")
        ax.axvline(0, color="#a3a29d", lw=1, ls="--")
        ax.set_title(title, fontsize=10, loc="left", color="#0b0b0b")
        ax.set_xlabel("Trading days from the first session that can react (day 0)", fontsize=8, color="#52514e")
        ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _, dec=dec: f"{v:.{dec}f}{unit}"))
        ax.set_xticks(range(-10, 11, 2))
        ax.grid(axis="y", color="#e6e5e0", lw=0.8)
        ax.spines[["top", "right"]].set_visible(False)
        ax.tick_params(labelsize=8, colors="#52514e")
    axes[0].legend(fontsize=8, frameon=False, loc="lower left")
    fig.suptitle("Implied vol drops and the stock moves on day 0, which is the day after an after-the-close "
                 "announcement. Option spreads widen around the event.", fontsize=10.5, x=0.01, ha="left")
    fig.text(0.01, 0.005, "Group 2 pilot: 10 S&P 500 stocks, 280 earnings events 2018-2025. "
             "Sources: OptionMetrics, I/B/E/S, Compustat, SEC EDGAR.", fontsize=7, color="#52514e")
    fig.tight_layout(rect=(0, 0.03, 1, 0.94))
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, facecolor="#fcfcfb")
    plt.close(fig)


def main() -> None:
    d = pd.read_csv(config.processed_dir(AREA) / "option_event_window.csv")
    d = d[d["status"] == "ok"]
    security = pd.read_csv(config.processed_dir("integration") / "security.csv")
    text = summarize(d, security)
    path = config.processed_dir(AREA) / "so_what_summary.md"
    path.write_text(text)
    figure(d)
    print(text)
    print(f"Wrote {path} and {FIG_PATH}")


if __name__ == "__main__":
    main()
