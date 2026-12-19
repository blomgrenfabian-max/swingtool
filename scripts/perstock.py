"""Fas 4: finns det BOLAGSSPECIFIKA tekniska regler som håller?

Kör:  python scripts/perstock.py            (tar ~7 min)
      python scripts/perstock.py --reuse    (räkna om statistiken från sparade resultat)

Frågan: en regel som fungerar på alla bolag har vi inte hittat. Men kanske
fungerar olika regler på olika bolag (EQT trendar, andra studsar ...)?

Upplägg (ärligt test, utan framtidsdata):
  1. För varje bolag och varje regel (se RULES): simulera affärer under
     TRÄNING 2013–2019 och mät regelns FÖRDEL = avkastning per dag i positionen
     minus samma mått för SLUMPVISA köp på samma bolag, samma period och med
     exakt samma utgångsregel. (Då jämförs bara själva köpsignalen.)
     Per dag och inte per affär: annars vinner regler som ligger kvar längre
     i en stigande marknad, oavsett hur bra signalen är.
  2. Välj för varje bolag den regel som hade störst fördel under träningen
     (minst MIN_TRADES affärer krävs, annars räknas bolaget inte).
  3. Mät den valda regelns fördel under TEST 2020–2026, som valet aldrig sett.
  4. Om "bäst förr" är bäst även sedan, finns något bolagsspecifikt.
     Om inte var det tur. Vi jämför med:
       - snittet av ALLA regler på samma bolag i testet (vad ett slumpvis regelval ger)
       - korrelationen mellan fördel i träning och fördel i test över alla par (bolag, regel)

Bara långa affärer (aktie eller bull-certifikat). Kostnader dras per affär, men
eftersom slumpköpen betalar samma kostnad påverkar de inte "fördelen".
Justerade kurser (utdelningar inräknade). Bolagen är dagens Large Cap –
överlevnadsbias finns, men den drabbar regel och slump lika.
"""
import sys
import warnings
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from swing import costs  # noqa: E402
from swing.data import fetch  # noqa: E402
from swing.indicators import add_all  # noqa: E402
from swing.levels import levels_asof_fast  # noqa: E402
from swing.signals import find_candidates  # noqa: E402
from swing.universe import OMXS30, get, name  # noqa: E402

warnings.filterwarnings("ignore")
OUT = ROOT / "output"
TRAIN = ("2013-01-01", "2019-12-31")
TEST = ("2020-01-01", "2026-12-31")
MIN_TRADES = 8          # färre affärer än så i träningen = för lite att välja på
N_BOOT = 5000

# ---------------------------------------------------------------------------
# Reglerna. Varje regel = en köpsignal + en utgångsregel.
#   stop_k     stopp så här många ATR under köpkursen
#   trail      True = stoppen flyttas upp efter högsta stängning (släpande)
#   max_hold   sälj senast efter så här många handelsdagar
#   exit       valfri säljsignal (beräknas på stängningen, sälj nästa öppning)
# ---------------------------------------------------------------------------
RULES = {
    "utbrott_trail": dict(desc="Utbrott över motstånd, släpande stopp 3 ATR",
                          stop_k=3, trail=True, max_hold=60, exit=None),
    "utbrott_kort": dict(desc="Utbrott över motstånd, sälj efter 10 dagar (stopp 2 ATR)",
                         stop_k=2, trail=False, max_hold=10, exit=None),
    "stöd_studs": dict(desc="Studs på stöd i upptrend, sälj efter 10 dagar (stopp 2 ATR)",
                       stop_k=2, trail=False, max_hold=10, exit=None),
    "topp50_trail": dict(desc="Ny 50-dagarstopp i upptrend, släpande stopp 3 ATR",
                         stop_k=3, trail=True, max_hold=60, exit=None),
    "ma50_kors": dict(desc="Korsar upp över MA50 i upptrend, sälj när den stänger under MA50",
                      stop_k=3, trail=False, max_hold=60, exit="under_ma50"),
    "översåld": dict(desc="RSI under 30, sälj när RSI över 50 (max 20 dagar, stopp 3 ATR)",
                     stop_k=3, trail=False, max_hold=20, exit="rsi_over_50"),
    "rekyl_upptrend": dict(desc="RSI under 40 i upptrend, sälj när RSI över 55 (max 20 d, stopp 3 ATR)",
                           stop_k=3, trail=False, max_hold=20, exit="rsi_over_55"),
}


def entry_signals(df: pd.DataFrame, levels) -> dict[str, np.ndarray]:
    """Köpsignaler (True/False per dag) för alla regler. Bara data t.o.m. signaldagen."""
    n = len(df)
    C, ma50, ma200, rsi = (df[c].to_numpy() for c in ("Close", "MA50", "MA200", "RSI14"))
    up = (C > ma200) & (ma50 > ma200)

    def from_cands(strategy):
        s = np.zeros(n, bool)
        s[find_candidates(df, levels, strategy)["i"].to_numpy(int)] = True
        return s

    brk = from_cands("breakout_long")
    prev_c, prev_ma50 = np.roll(C, 1), np.roll(ma50, 1)
    cross = (C > ma50) & (prev_c <= prev_ma50) & up
    cross[0] = False
    prev_rsi = np.roll(rsi, 1)
    return {
        "utbrott_trail": brk, "utbrott_kort": brk,
        "stöd_studs": from_cands("pullback_long"),
        "topp50_trail": from_cands("donchian_long"),
        "ma50_kors": cross,
        "översåld": (rsi < 30) & (prev_rsi >= 30),          # första dagen under 30
        "rekyl_upptrend": up & (rsi < 40) & (prev_rsi >= 40),
    }


def exit_signals(df: pd.DataFrame) -> dict[str, np.ndarray]:
    C, ma50, rsi = df["Close"].to_numpy(), df["MA50"].to_numpy(), df["RSI14"].to_numpy()
    return {"under_ma50": C < ma50, "rsi_over_50": rsi > 50, "rsi_over_55": rsi > 55}


def trade_from(i: int, arr: dict, rule: dict, xsig, end: int):
    """Simulera EN lång affär med signal dag i (köp på öppningen dag i+1).

    Returnerar (bruttoavkastning, utgångsdag) eller None. `end` = sista tillåtna dag.
    """
    O, L, C, atr = arr["O"], arr["L"], arr["C"], arr["ATR"]
    e = i + 1
    if e > end or np.isnan(atr[i]):
        return None
    entry = O[e]
    stop = entry - rule["stop_k"] * atr[i]
    highest = entry
    last = min(e + rule["max_hold"] - 1, end)
    for j in range(e, last + 1):
        if j > e and O[j] <= stop:                         # gap under stoppen
            return O[j] / entry - 1, j
        if L[j] <= stop:
            return stop / entry - 1, j
        if j < last and xsig is not None and xsig[j]:      # säljsignal -> sälj nästa öppning
            return O[j + 1] / entry - 1, j + 1
        if rule["trail"]:
            highest = max(highest, C[j])
            stop = max(stop, highest - rule["stop_k"] * atr[j])
    return C[last] / entry - 1, last


def run_rule(sig, arr, rule, xsig, lo, hi):
    """Följ signalerna i perioden [lo, hi], en position i taget.

    Returnerar listor med avkastning och antal dagar i positionen per affär.
    """
    rets, days, free = [], [], lo
    for i in np.flatnonzero(sig[lo:hi + 1]) + lo:
        if i < free:
            continue
        t = trade_from(i, arr, rule, xsig, hi)
        if t is None:
            continue
        rets.append(t[0])
        days.append(t[1] - i)          # köp dag i+1 ... sälj dag t[1]
        free = t[1] + 1
    return rets, days


def random_per_day(arr, rule, xsig, valid, lo, hi):
    """Avkastning per positionsdag för SLUMPVISA köp med samma utgång.

    Räknas som om man köpt varje giltig dag: summa avkastning / summa dagar.
    Per dag (inte per affär) eftersom slumpköp med säljsignal ofta säljs direkt –
    då skulle regler som håller längre vinna bara för att de ligger kvar i marknaden.
    """
    r = d = 0.0
    for i in range(lo, hi):
        if valid[i]:
            t = trade_from(i, arr, rule, xsig, hi)
            if t is not None:
                r += t[0]
                d += t[1] - i
    return r / d if d else np.nan


def analyse_stock(t: str) -> list[dict]:
    df = add_all(fetch(t, adjusted=True))
    levels = levels_asof_fast(df)
    arr = {"O": df["Open"].to_numpy(), "L": df["Low"].to_numpy(),
           "C": df["Close"].to_numpy(), "ATR": df["ATR14"].to_numpy()}
    valid = df["MA200"].notna().to_numpy() & df["ATR14"].notna().to_numpy()
    entries, exits = entry_signals(df, levels), exit_signals(df)
    cost = costs.stock_cost_kr(costs.ASSUMPTIONS["spread_omxs30" if t in OMXS30 else "spread_other"]) \
        / costs.POSITION

    rows = []
    for per, (a, b) in (("train", TRAIN), ("test", TEST)):
        idx = np.flatnonzero((df.index >= a) & (df.index <= b))
        if len(idx) < 250:                                  # mindre än ~1 år data
            continue
        lo, hi = idx[0], idx[-1]
        for key, rule in RULES.items():
            xsig = exits[rule["exit"]] if rule["exit"] else None
            rets, days = run_rule(entries[key] & valid, arr, rule, xsig, lo, hi)
            rnd = random_per_day(arr, rule, xsig, valid, lo, hi)
            n, sd = len(rets), sum(days)
            day = sum(rets) / sd if sd else np.nan              # brutto per positionsdag
            rows.append({"ticker": t, "period": per, "rule": key, "n": n, "days": sd,
                         "per_trade_net": float(np.mean(rets)) - cost if n else np.nan,
                         "day_gross": day, "day_net": (sum(rets) - n * cost) / sd if sd else np.nan,
                         "random_day": rnd, "edge": day - rnd if n else np.nan,
                         "win": float(np.mean(np.array(rets) > cost)) if n else np.nan})
    return rows


def boot_ci(x, n=N_BOOT, seed=1):
    x = np.asarray(x, float)
    rng = np.random.default_rng(seed)
    m = rng.choice(x, (n, len(x))).mean(axis=1)
    return np.percentile(m, 2.5), np.percentile(m, 97.5)


def spearman(a, b) -> float:
    """Rangkorrelation (utan scipy): korrelationen mellan rangordningarna."""
    return float(np.corrcoef(pd.Series(a).rank(), pd.Series(b).rank())[0, 1])


def pc(x):
    """Avkastning per positionsdag -> procent i årstakt (250 handelsdagar)."""
    return f"{x * 250 * 100:+.1f} %".replace(".", ",")


def main():
    cache = OUT / "fas4_perstock_all.csv"
    if "--reuse" in sys.argv and cache.exists():           # hoppa över simuleringen
        res = pd.read_csv(cache)
    else:
        tickers = get("largecap")
        all_rows = []
        for k, t in enumerate(tickers, 1):
            print(f"  {k}/{len(tickers)} {t}        ", end="\r", flush=True)
            try:
                all_rows += analyse_stock(t)
            except Exception as ex:                         # noqa: BLE001
                print(f"\n  hoppar över {t}: {ex}")
        print()
        res = pd.DataFrame(all_rows)
        res.to_csv(cache, index=False)

    # Tabell: (bolag, regel) -> fördel i träning och test
    w = res.pivot_table(index=["ticker", "rule"], columns="period",
                        values=["edge", "n", "day_net"]).dropna()
    w.columns = [f"{a}_{b}" for a, b in w.columns]
    w = w[w["n_train"] >= MIN_TRADES].reset_index()
    log = []

    def p(s=""):
        print(s)
        log.append(s)

    p("FAS 4 – bolagsspecifika regler, Large Cap")
    p(f"Träning {TRAIN[0][:4]}–{TRAIN[1][:4]}, test {TEST[0][:4]}–{TEST[1][:4]}. "
      f"Fördel = avkastning per dag i positionen minus slumpköp\n"
      f"med samma utgång, uppräknad till årstakt (x 250 dagar). Alla siffror nedan i %/år i marknaden.")
    p(f"Par (bolag, regel) med minst {MIN_TRADES} affärer i träningen: {len(w)}, "
      f"bolag: {w.ticker.nunique()}")
    p()

    # 1) Regler i snitt över alla bolag
    p("1) Varje regel i snitt över alla bolag (fördel mot slump)")
    p(f"{'regel':16} {'träning':>9} {'test':>9}  {'affärer test':>12}  andel bolag >0 i test")
    for key in RULES:
        s = w[w.rule == key]
        p(f"{key:16} {pc(s.edge_train.mean()):>9} {pc(s.edge_test.mean()):>9}  "
          f"{int(s.n_test.sum()):>12}  {(s.edge_test > 0).mean():.0%}")
    p()

    # 2) Korrelation träning -> test
    rho = spearman(w.edge_train, w.edge_test)
    # Inom bolag: tar bort att vissa bolag har högre fördel för alla regler
    w["train_dm"] = w.edge_train - w.groupby("ticker").edge_train.transform("mean")
    w["test_dm"] = w.edge_test - w.groupby("ticker").edge_test.transform("mean")
    rho_within = spearman(w.train_dm, w.test_dm)
    # Permutationstest för korrelationen inom bolag
    rng = np.random.default_rng(7)
    perm = []
    for _ in range(2000):
        sh = w.groupby("ticker").test_dm.transform(lambda s: rng.permutation(s.to_numpy()))
        perm.append(spearman(w.train_dm, sh))
    p_val = float(np.mean(np.array(perm) >= rho_within))
    p("2) Håller fördelen i sig? Rangkorrelation mellan fördel i träning och i test")
    p(f"   alla par:                     {rho:+.3f}")
    p(f"   inom varje bolag (regelvalet): {rho_within:+.3f}   (p = {p_val:.3f}, "
      f"0 = ingen koppling, 1 = perfekt)")
    p()

    # 3) Välj bästa regel per bolag i träningen och mät i test
    best = w.loc[w.groupby("ticker").edge_train.idxmax()].copy()
    avg_rule = w.groupby("ticker").edge_test.mean().rename("avg_test")
    best = best.join(avg_rule, on="ticker")
    best["vs_avg"] = best.edge_test - best.avg_test
    lo, hi = boot_ci(best.vs_avg)
    lo2, hi2 = boot_ci(best.edge_test)
    p("3) Bästa regeln per bolag (vald på träningen), mätt i testet")
    p(f"   bolag: {len(best)}")
    p(f"   fördel i träning (snitt):           {pc(best.edge_train.mean())}")
    p(f"   fördel i test (snitt):              {pc(best.edge_test.mean())}   "
      f"95 % KI {pc(lo2)} till {pc(hi2)}")
    p(f"   snitt av alla regler i test:        {pc(best.avg_test.mean())}")
    p(f"   vald regel minus snittregel i test: {pc(best.vs_avg.mean())}   95 % KI {pc(lo)} till {pc(hi)}")
    p(f"   valda regeln slog slumpen i test:   {(best.edge_test > 0).mean():.0%} av bolagen "
      f"(alla par: {(w.edge_test > 0).mean():.0%})")
    p(f"   valda regeln slog snittregeln:      {(best.vs_avg > 0).mean():.0%} av bolagen")
    p(f"   valda regeln netto efter kostnad:   {pc(best.day_net_test.mean())} (köp och behåll: ca +10 %/år)")
    p()
    p("   Vilken regel valdes hur ofta:")
    for key, c in best.rule.value_counts().items():
        p(f"     {key:16} {c}")
    p()

    # 4) Topp 10 i träningen – "de tydligaste" fallen
    top = w.sort_values("edge_train", ascending=False).head(10)
    p("4) De 10 starkaste paren (bolag, regel) i träningen – hur gick det sedan?")
    p(f"{'bolag':18} {'regel':16} {'träning':>9} {'n':>3} {'test':>9} {'n':>3}")
    for r in top.itertuples():
        p(f"{name(r.ticker):18} {r.rule:16} {pc(r.edge_train):>9} {int(r.n_train):>3} "
          f"{pc(r.edge_test):>9} {int(r.n_test):>3}")
    p()

    # 5) Bevakningslistan, inkl. bolag med för kort historik
    import tomllib
    wl = tomllib.loads((ROOT / "config.toml").read_text())["watchlist"]
    p("5) Bevakningslistan: bästa regel i träningen -> utfall i testet")
    for t in wl:
        b = best[best.ticker == t]
        if b.empty:
            s = res[(res.ticker == t) & (res.period == "test")]
            if s.empty:
                p(f"   {name(t):14} ingen data")
                continue
            bt = s.loc[s.edge.idxmax()] if s.edge.notna().any() else None
            extra = (f" (bara testperiod: bästa {bt.rule} {pc(bt.edge)} på {int(bt.n)} affärer – "
                     "efterhandsval, inte ett test)") if bt is not None else ""
            p(f"   {name(t):14} för kort historik för träning{extra}")
            continue
        b = b.iloc[0]
        p(f"   {name(t):14} {b.rule:16} träning {pc(b.edge_train)} ({int(b.n_train)} aff.)  "
          f"test {pc(b.edge_test)} ({int(b.n_test)} aff.)")

    best.to_csv(OUT / "fas4_perstock_best.csv", index=False)
    w.to_csv(OUT / "fas4_perstock_pairs.csv", index=False)
    (OUT / "fas4_perstock_log.txt").write_text("\n".join(log) + "\n")

    # Spridningsdiagram: träning mot test
    fig, ax = plt.subplots(1, 2, figsize=(12, 5))
    ax[0].scatter(w.edge_train * 25000, w.edge_test * 25000, s=8, alpha=0.4, color="#64748b")
    ax[0].scatter(best.edge_train * 25000, best.edge_test * 25000, s=16, color="#dc2626",
                  label="vald regel per bolag")
    ax[0].axhline(0, color="k", lw=0.6)
    ax[0].axvline(0, color="k", lw=0.6)
    ax[0].set_xlabel("Fördel mot slump i träning 2013–2019 (%/år i marknaden)")
    ax[0].set_ylabel("Fördel mot slump i test 2020–2026 (%/år i marknaden)")
    ax[0].set_title(f"Alla par (bolag, regel). Rangkorrelation {rho:+.2f}")
    ax[0].legend()
    ax[1].hist(best.vs_avg * 25000, bins=30, color="#2563eb", alpha=0.7)
    ax[1].axvline(0, color="k", lw=0.8)
    ax[1].set_xlabel("Vald regel minus snittregel i test (%/år i marknaden)")
    ax[1].set_ylabel("Antal bolag")
    ax[1].set_title("Gav valet av regel något i testet?")
    fig.tight_layout()
    fig.savefig(OUT / "fas4_perstock.png", dpi=120)
    print(f"\nSparat: {OUT / 'fas4_perstock_log.txt'}")


if __name__ == "__main__":
    main()
