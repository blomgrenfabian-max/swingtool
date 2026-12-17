"""Testregeln: utbrott över motstånd med volym och lagom RSI.

Regeln (bedöms på stängningskursen, köp sker NÄSTA dags öppning):
  KÖP  om  - dagens stängning går över närmaste motstånd (nivån närmast ovanför
             gårdagens stängning),
           - volymen är högre än 20-dagarssnittet (VolRatio > vol_mult),
           - RSI14 ligger mellan rsi_min och rsi_max,
           - (valfritt) kursen ligger över MA200 = upptrend.
  STOP     - stop_mode="broken": strax under nivån vi just bröt (den blir nytt stöd)
             stop_mode="prior":  strax under nästa stöd nedanför den brutna nivån.
  MÅL      - nästa motståndsnivå ovanför.
  Affären tas bara om risk/reward = (mål - kurs) / (kurs - stop) >= min_rr.
  Säljer också efter max_hold handelsdagar om varken stop eller mål nåtts.

Nivåerna kommer från levels.levels_asof_series och använder bara data som
fanns tillgänglig den dagen (ingen framtidsdata).
"""
from __future__ import annotations

import pandas as pd
from backtesting import Strategy


class BreakoutStrategy(Strategy):
    # Parametrar – kan ändras från backtesten
    rsi_min = 40
    rsi_max = 65
    vol_mult = 1.0
    min_rr = 1.5
    max_hold = 30
    stop_mode = "broken"
    stop_buffer = 0.01   # stop 1 % under nivån, så att vi inte stoppas ut på brus
    trend_filter = False
    levels: pd.Series = None   # sätts utifrån: datum -> array med nivåpriser

    def init(self):
        # Indikatorerna är redan uträknade som kolumner i datan; I() gör bara
        # att de visas i backtesting.py:s interaktiva graf.
        self.I(lambda: self.data.RSI14, name="RSI14", overlay=False)
        self.entry_bar = None

    def next(self):
        i = len(self.data) - 1

        # --- Hantera öppen position: tidsstopp ---
        if self.position:
            if i - self.entry_bar >= self.max_hold:
                self.position.close()
            return

        if i < 1:
            return
        # Nivåer som var kända igår (innan dagens stapel)
        lv = self.levels.get(self.data.index[-2])
        if lv is None or len(lv) < 3:
            return

        close, prev_close = self.data.Close[-1], self.data.Close[-2]
        above = lv[lv > prev_close]
        if len(above) == 0:
            return
        resistance = above[0]                       # närmaste motstånd

        broke_out = close > resistance
        volume_ok = self.data.VolRatio[-1] > self.vol_mult
        rsi_ok = self.rsi_min <= self.data.RSI14[-1] <= self.rsi_max
        trend_ok = (not self.trend_filter) or close > self.data.MA200[-1]
        if not (broke_out and volume_ok and rsi_ok and trend_ok):
            return

        # Stop
        if self.stop_mode == "broken":
            support = resistance
        else:
            below = lv[lv < resistance]
            if len(below) == 0:
                return
            support = below[-1]
        stop = support * (1 - self.stop_buffer)

        # Mål = nästa nivå ovanför dagens stängning
        targets = lv[lv > close * 1.005]
        if len(targets) == 0:
            return
        target = targets[0]

        rr = (target - close) / (close - stop)
        if rr < self.min_rr:
            return

        # Köp med ~hela kontot (vi testar regeln, inte positionsstorlek)
        self.buy(size=0.95, sl=stop, tp=target)
        self.entry_bar = i + 1  # fylls på nästa dags öppning


class BuyAndHold(Strategy):
    """Jämförelse: köp första dagen och behåll till slutet."""
    def init(self):
        pass

    def next(self):
        if not self.position:
            self.buy(size=0.95)
