"""Use cases priced with real quotes: a short at-the-money straddle held through earnings.

    python -m src.options.trades

Reads data/processed/options/option_event_straddle.csv (the same call and put on every day). Writes:
    data/processed/options/trades_summary.md
    docs/figures/trade_naive_vs_correct.png   use case 1: what the event date does to the result
    docs/figures/trade_cost_waterfall.png     use case 3: midpoint P&L minus each half-spread
    docs/figures/trade_implied_vs_actual.png  use case 2: was the earnings move priced right

The trade: sell the straddle at the close of the entry day, buy it back at the close of the exit day.
    correct dating  entry day -1, exit day 0 (holds through the news)
    naive dating    the backtest takes the announcement date as the event day. For AMC events that is
                    day -1, so it sells on day -2 and buys back on day -1, before the news. For BMO
                    events the announcement date is day 0, so naive and correct are the same trade.
P&L is a share of the entry midpoint premium.
    gross (midpoint fills)  (mid_entry - mid_exit) / mid_entry
    net (real fills)        (bid_entry - offer_exit) / mid_entry, sell at the bid and buy at the offer
Implied move: straddle midpoint on day -1 / stock close on day -1, roughly the expected absolute move to
expiry (1 to 7 days after day 0). Actual move: absolute stock return on day 0.
"""
from __future__ import annotations

import pandas as pd

from ..common import config

AREA = "options"
FIGS = config.ROOT / "docs" / "figures"
COLORS = {"AMC": "#2a78d6", "BMO": "#eb6834"}
LABELS = {"AMC": "After the close (AMC)", "BMO": "Before the open (BMO)"}
INK, MUTED, GRID, SURFACE = "#0b0b0b", "#52514e", "#e6e5e0", "#fcfcfb"
NOTE = "Group 2 pilot: 10 S&P 500 stocks, 280 earnings events 2018-2025. Source: OptionMetrics quotes."


def per_event(s: pd.DataFrame) -> pd.DataFrame:
    """One row per event with the trades and moves. Stops if a trade day is not quoted."""
    need = s[s["rel_day"].isin([-2, -1, 0])]
    bad = need[need["status"] != "ok"]
    if not bad.empty:
        raise SystemExit(f"{len(bad)} straddle rows on days -2 to 0 are not ok, first: {bad.iloc[0].to_dict()}")
    w = need.pivot_table(index=["permno", "period_end", "final_timing"], columns="rel_day",
                         values=["straddle_bid", "straddle_offer", "straddle_mid", "close", "ret"])

    def leg(entry: int, exit_: int) -> dict:
        m = w[("straddle_mid", entry)]
        return {"gross": (m - w[("straddle_mid", exit_)]) / m,
                "entry_cost": (m - w[("straddle_bid", entry)]) / m,
                "exit_cost": (w[("straddle_offer", exit_)] - w[("straddle_mid", exit_)]) / m}

    correct, early = leg(-1, 0), leg(-2, -1)
    out = pd.DataFrame({f"correct_{k}": v for k, v in correct.items()})
    for k, v in early.items():
        out[f"naive_{k}"] = v
    out = out.reset_index()
    is_bmo = out["final_timing"] != "AMC"  # for BMO the announcement date is day 0: naive is the correct trade
    for k in correct:
        out.loc[is_bmo, f"naive_{k}"] = out.loc[is_bmo, f"correct_{k}"]
    for d in ("correct", "naive"):
        out[f"{d}_net"] = out[f"{d}_gross"] - out[f"{d}_entry_cost"] - out[f"{d}_exit_cost"]
    out["implied_move"] = (w[("straddle_mid", -1)] / w[("close", -1)]).values
    out["actual_move"] = w[("ret", 0)].abs().values
    return out


def summarize(e: pd.DataFrame, security: pd.DataFrame) -> str:
    pct = lambda x: f"{x:.1%}"
    lines = ["# Use cases with real quotes: short straddle through earnings", "",
             f"Events: {len(e)}. Same call and put on every day, chosen on day -1 (see straddle.py).", "",
             "## 1. Naive vs correct dating (P&L as a share of the entry premium, mean per event)", "",
             "| Timing | Dating | Trade days | Gross (midpoint) | Net (bid and offer) | Profitable after costs | Worst event |",
             "| --- | --- | --- | --- | --- | --- | --- |"]
    for t, g in e.groupby("final_timing"):
        for d, days in [("naive", "-2 to -1" if t == "AMC" else "-1 to 0"), ("correct", "-1 to 0")]:
            if t != "AMC" and d == "naive":
                continue
            lines.append(f"| {t} | {d if t == 'AMC' else 'either (same trade)'} | {days} | {pct(g[f'{d}_gross'].mean())} | "
                         f"{pct(g[f'{d}_net'].mean())} | {(g[f'{d}_net'] > 0).mean():.0%} | {pct(g[f'{d}_net'].min())} |")
    amc = e[e["final_timing"] == "AMC"]
    lines += ["", "Read: dated correctly, the AMC trade holds through the news and loses "
              f"{pct(-amc['correct_net'].mean())} of the premium on average after costs, with a median of "
              f"{pct(amc['correct_net'].median())} and large losses on big moves. Dated naively it never holds through "
              f"the news and shows {pct(amc['naive_net'].mean())}: a backtest with the wrong date measures a quiet "
              "day and hides the risk of the trade it means to test.", "",
              "## 3. Cost waterfall (mean per event, share of the entry premium, correct dating)", "",
              "| Timing | Gross (midpoint) | Entry half-spread | Exit half-spread | Net |", "| --- | --- | --- | --- | --- |"]
    for t, g in e.groupby("final_timing"):
        lines.append(f"| {t} | {pct(g['correct_gross'].mean())} | -{pct(g['correct_entry_cost'].mean())} | "
                     f"-{pct(g['correct_exit_cost'].mean())} | {pct(g['correct_net'].mean())} |")
    lines += ["", "## 2. Was the earnings move priced right?", "",
              "| Timing | Mean implied move | Mean actual move | Median actual / implied | Actual bigger than implied |",
              "| --- | --- | --- | --- | --- |"]
    for t, g in e.groupby("final_timing"):
        lines.append(f"| {t} | {pct(g['implied_move'].mean())} | {pct(g['actual_move'].mean())} | "
                     f"{(g['actual_move'] / g['implied_move']).median():.2f} | {(g['actual_move'] > g['implied_move']).mean():.0%} |")
    by = e.merge(security[["permno", "pilot_ticker"]], on="permno")
    lines += ["", "## By company (correct dating)", "",
              "| Ticker | Timing | Events | Mean net | Profitable | Mean implied move | Mean actual move |",
              "| --- | --- | --- | --- | --- | --- | --- |"]
    for (tic, t), g in by.groupby(["pilot_ticker", "final_timing"]):
        lines.append(f"| {tic} | {t} | {len(g)} | {pct(g['correct_net'].mean())} | {(g['correct_net'] > 0).mean():.0%} | "
                     f"{pct(g['implied_move'].mean())} | {pct(g['actual_move'].mean())} |")
    lines += ["", "## Caveats", "",
              "* One contract pair per event, closes only. No hedging, margin or early assignment.",
              "* The straddle expires 1 to 7 days after day 0, so the implied move covers a few days and the "
              "actual move only day 0. This tilts the comparison toward implied > actual.",
              "* Every AMC company is a tech name, so AMC vs BMO is also a sector split.",
              "* 10 large, liquid stocks: costs for the wider index will be higher."]
    return "\n".join(lines) + "\n"


def _style(ax, plt_ticker, fmt="{:.0f}%"):
    ax.grid(axis="y", color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    ax.spines[["top", "right"]].set_visible(False)
    ax.tick_params(labelsize=8, colors=MUTED)
    ax.yaxis.set_major_formatter(plt_ticker.FuncFormatter(lambda v, _: fmt.format(v)))


def figures(e: pd.DataFrame) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib import ticker

    FIGS.mkdir(parents=True, exist_ok=True)
    amc = e[e["final_timing"] == "AMC"]

    # Use case 1: AMC events, naive vs correct dating, gross and net, plus the share profitable.
    fig, ax = plt.subplots(figsize=(7.5, 4.2), dpi=200)
    cats = ["Naive date\n(sell day -2, buy day -1)", "Correct date\n(sell day -1, buy day 0)"]
    gross = [amc["naive_gross"].mean() * 100, amc["correct_gross"].mean() * 100]
    net = [amc["naive_net"].mean() * 100, amc["correct_net"].mean() * 100]
    x = range(2)
    b1 = ax.bar([i - 0.19 for i in x], gross, 0.36, color="#a3c4ec", label="Midpoint fills")
    b2 = ax.bar([i + 0.19 for i in x], net, 0.36, color=COLORS["AMC"], label="Real fills (bid and offer)")
    for bars in (b1, b2):
        for r in bars:
            v = r.get_height()
            ax.annotate(f"{v:+.1f}%", (r.get_x() + r.get_width() / 2, v), xytext=(0, 3 if v >= 0 else -11),
                        textcoords="offset points", ha="center", fontsize=8, color=INK)
    wins = [(amc["naive_net"] > 0).mean(), (amc["correct_net"] > 0).mean()]
    worst = [amc["naive_net"].min() * 100, amc["correct_net"].min() * 100]
    ax.set_xticks(list(x), [f"{c}\nprofitable {w:.0%}, worst {m:.0f}%" for c, w, m in zip(cats, wins, worst)], fontsize=8)
    ax.axhline(0, color=MUTED, lw=0.8)
    ax.margins(y=0.15)
    _style(ax, ticker)
    ax.set_ylabel("Mean P&L, share of premium", fontsize=8, color=MUTED)
    ax.legend(fontsize=8, frameon=False, loc="upper right")
    ax.set_title("Short straddle on after-the-close earnings (112 events): the naive date never holds\n"
                 "through the news, so it shows a small gain and hides the losses on big moves",
                 fontsize=9.5, loc="left", color=INK)
    fig.text(0.01, 0.01, NOTE, fontsize=6.5, color=MUTED)
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(FIGS / "trade_naive_vs_correct.png", facecolor=SURFACE)
    plt.close(fig)

    # Use case 3: cost waterfall per timing group.
    fig, axes = plt.subplots(1, 2, figsize=(10, 4.2), dpi=200, sharey=True)
    lo, hi = 0.0, 0.0
    for ax, t in zip(axes, ["AMC", "BMO"]):
        g = e[e["final_timing"] == t]
        steps = [g["correct_gross"].mean(), -g["correct_entry_cost"].mean(), -g["correct_exit_cost"].mean()]
        net_v = g["correct_net"].mean()
        names = ["Midpoint\nP&L", "Entry\nhalf-spread", "Exit\nhalf-spread", "Net\nP&L"]
        running = 0.0
        for i, v in enumerate(steps):
            ax.bar(i, v * 100, bottom=running * 100, color=COLORS[t] if i == 0 else "#c3c2b7", width=0.6)
            top = max(running, running + v)
            ax.annotate(f"{v * 100:+.1f}%", (i, top * 100), xytext=(0, 3), textcoords="offset points",
                        ha="center", fontsize=8, color=INK)
            running += v
        lo, hi = min(lo, running, net_v), max(hi, steps[0], net_v)
        net_v = 0.0 if abs(net_v) < 0.0005 else net_v
        ax.bar(3, net_v * 100, color=COLORS[t], width=0.6)
        ax.annotate(f"{net_v * 100:+.1f}%", (3, max(net_v, 0) * 100), xytext=(0, 3), textcoords="offset points",
                    ha="center", fontsize=8, color=INK)
        ax.axhline(0, color=MUTED, lw=0.8)
        ax.set_xticks(range(4), names, fontsize=8)
        _style(ax, ticker, "{:.0f}%")
        ax.set_title(f"{LABELS[t]}, {len(g)} events", fontsize=9.5, loc="left", color=INK)
    axes[0].set_ylim(lo * 100 - 1, hi * 100 + 1)
    axes[0].set_ylabel("Mean per event, share of premium", fontsize=8, color=MUTED)
    fig.suptitle("Short straddle from day -1 to day 0: the bid-ask spread takes 2 to 4 points of premium,\n"
                 "which is the whole edge for before-the-open names", fontsize=10, x=0.01, ha="left", color=INK)
    fig.text(0.01, 0.01, NOTE, fontsize=6.5, color=MUTED)
    fig.tight_layout(rect=(0, 0.03, 1, 0.9))
    fig.savefig(FIGS / "trade_cost_waterfall.png", facecolor=SURFACE)
    plt.close(fig)

    # Use case 2: implied vs actual move.
    fig, ax = plt.subplots(figsize=(6.2, 5.2), dpi=200)
    lim = max(e["implied_move"].max(), e["actual_move"].max()) * 100 * 1.05
    ax.plot([0, lim], [0, lim], color=MUTED, lw=1, ls="--")
    ax.annotate("actual = implied", (lim * 0.72, lim * 0.76), fontsize=7.5, color=MUTED, rotation=38)
    for t in ["BMO", "AMC"]:
        g = e[e["final_timing"] == t]
        ax.scatter(g["implied_move"] * 100, g["actual_move"] * 100, s=16, color=COLORS[t], alpha=0.75,
                   edgecolors=SURFACE, linewidths=0.6,
                   label=f"{LABELS[t]}: actual above implied in {(g['actual_move'] > g['implied_move']).mean():.0%}")
    ax.set_xlim(0, lim)
    ax.set_ylim(0, lim)
    ax.set_xlabel("Implied move: straddle price on day -1 / stock price", fontsize=8, color=MUTED)
    ax.set_ylabel("Actual move: absolute stock return on day 0", fontsize=8, color=MUTED)
    _style(ax, ticker)
    ax.xaxis.set_major_formatter(ticker.FuncFormatter(lambda v, _: f"{v:.0f}%"))
    ax.legend(fontsize=7.5, frameon=False, loc="upper left")
    ax.set_title("Options usually price a bigger earnings move than happens,\nbut the misses are large",
                 fontsize=9.5, loc="left", color=INK)
    fig.text(0.01, 0.01, NOTE, fontsize=6, color=MUTED)
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(FIGS / "trade_implied_vs_actual.png", facecolor=SURFACE)
    plt.close(fig)


def main() -> None:
    s = pd.read_csv(config.processed_dir(AREA) / "option_event_straddle.csv")
    e = per_event(s)
    security = pd.read_csv(config.processed_dir("integration") / "security.csv")
    text = summarize(e, security)
    (config.processed_dir(AREA) / "trades_summary.md").write_text(text)
    figures(e)
    print(text)
    print(f"Wrote trades_summary.md and three figures in {FIGS}")


if __name__ == "__main__":
    main()
