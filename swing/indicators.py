"""Tekniska indikatorer, skrivna med ren pandas så att det syns exakt hur de räknas.

(pandas-ta hade fungerat också, men den har haft problem med nya numpy/Python-versioner,
och egen kod är bara några rader per indikator.)
"""
import pandas as pd


def sma(series: pd.Series, n: int) -> pd.Series:
    """Glidande medelvärde (Simple Moving Average) över n dagar."""
    return series.rolling(n).mean()


def ema(series: pd.Series, n: int) -> pd.Series:
    """Exponentiellt glidande medelvärde – ger senaste dagarna mer vikt."""
    return series.ewm(span=n, adjust=False).mean()


def rsi(close: pd.Series, n: int = 14) -> pd.Series:
    """RSI enligt Wilder (samma som de flesta grafverktyg visar).

    RSI = 100 - 100 / (1 + snittuppgång / snittnedgång). Över 70 brukar kallas
    "överköpt", under 30 "översåld".
    """
    change = close.diff()
    gain = change.clip(lower=0)
    loss = -change.clip(upper=0)
    # Wilders utjämning motsvarar en EMA med alpha = 1/n
    avg_gain = gain.ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    avg_loss = loss.ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    rs = avg_gain / avg_loss
    return 100 - 100 / (1 + rs)


def macd(close: pd.Series, fast: int = 12, slow: int = 26, signal: int = 9) -> pd.DataFrame:
    """MACD-linje = EMA12 - EMA26, signallinje = EMA9 av MACD, histogram = skillnaden."""
    line = ema(close, fast) - ema(close, slow)
    sig = ema(line, signal)
    return pd.DataFrame({"MACD": line, "MACD_signal": sig, "MACD_hist": line - sig})


def atr(df: pd.DataFrame, n: int = 14) -> pd.Series:
    """Average True Range – genomsnittlig dagsrörelse i kronor. Bra för att mäta volatilitet."""
    prev_close = df["Close"].shift()
    true_range = pd.concat([df["High"] - df["Low"],
                            (df["High"] - prev_close).abs(),
                            (df["Low"] - prev_close).abs()], axis=1).max(axis=1)
    return true_range.ewm(alpha=1 / n, adjust=False, min_periods=n).mean()


def add_all(df: pd.DataFrame) -> pd.DataFrame:
    """Lägg till alla indikatorer som nya kolumner och returnera en kopia."""
    out = df.copy()
    out["MA50"] = sma(out["Close"], 50)
    out["MA200"] = sma(out["Close"], 200)
    out["RSI14"] = rsi(out["Close"], 14)
    out = out.join(macd(out["Close"]))
    out["VolMA20"] = sma(out["Volume"], 20)
    out["VolRatio"] = out["Volume"] / out["VolMA20"]   # 1.5 = 50 % mer volym än snittet
    out["ATR14"] = atr(out, 14)
    return out
