"""Rita kursgraf med glidande medelvärden och stöd/motstånd."""
from __future__ import annotations

import matplotlib
matplotlib.use("Agg")  # rita till fil, inget fönster behövs
import matplotlib.pyplot as plt
import pandas as pd

from .levels import Level


def plot_chart(df: pd.DataFrame, levels: list[Level], title: str, path: str,
               days: int = 500, trade: dict | None = None) -> None:
    """Kurs + MA50/MA200 + nivåer överst, volym i mitten, RSI längst ned.

    trade: valfri dict med 'anchor', 'stop', 'target' – ritas som heldragna linjer
    så att man ser exakt vilken nivå en signal bygger på.
    """
    d = df.iloc[-days:]
    price = d["Close"].iloc[-1]
    fig, (ax, axv, axr) = plt.subplots(3, 1, figsize=(13, 9), sharex=True,
                                       gridspec_kw={"height_ratios": [4, 1, 1]})

    ax.plot(d.index, d["Close"], color="#222222", lw=1.2, label="Stängning")
    ax.plot(d.index, d["MA50"], color="#1f77b4", lw=1.2, label="MA50")
    ax.plot(d.index, d["MA200"], color="#d62728", lw=1.2, label="MA200")
    for lv in levels:
        # Grönt = stöd (under kursen), rött = motstånd (över kursen)
        color = "#2ca02c" if lv.price < price else "#d62728"
        ax.axhline(lv.price, color=color, ls="--", lw=1, alpha=0.8)
        # Etikett i högerkanten, utanför ritytan (x i axel-koordinater, y i kronor)
        ax.text(1.005, lv.price, f"{lv.price:.1f} kr ({lv.touches}x)",
                transform=ax.get_yaxis_transform(), va="center", fontsize=8, color=color)
    if trade:
        for key, color, label in [("anchor", "#7f7f7f", "signalnivå"),
                                  ("stop", "#d62728", "STOP"), ("target", "#2ca02c", "MÅL")]:
            ax.axhline(trade[key], color=color, lw=1.8)
            ax.text(d.index[len(d) // 2], trade[key], f" {label} {trade[key]:.2f}",
                    va="bottom", fontsize=9, color=color, fontweight="bold")
    ax.set_title(title)
    ax.set_ylabel("SEK")
    ax.legend(loc="upper left", fontsize=8)
    ax.grid(alpha=0.3)

    axv.bar(d.index, d["Volume"], color="#999999", width=1)
    axv.plot(d.index, d["VolMA20"], color="#ff7f0e", lw=1, label="Volym snitt 20d")
    axv.set_ylabel("Volym")
    axv.legend(loc="upper left", fontsize=8)
    axv.grid(alpha=0.3)

    axr.plot(d.index, d["RSI14"], color="#9467bd", lw=1)
    axr.axhline(70, color="grey", ls=":", lw=0.8)
    axr.axhline(30, color="grey", ls=":", lw=0.8)
    axr.set_ylim(0, 100)
    axr.set_ylabel("RSI14")
    axr.grid(alpha=0.3)

    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
