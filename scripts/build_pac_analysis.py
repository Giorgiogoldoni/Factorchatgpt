import csv, json
from pathlib import Path
import numpy as np
import pandas as pd
import yfinance as yf

# Mapping esplicita ai listing Yahoo Finance del catalogo FactorChatGPT.
MAP = {
    "SPEQ":"SPEQ.MI","MWEQ":"MWEQ.MI","MEEQ":"MEEQ.MI","IEWQ":"IEWQ.MI","WELE":"WELE.MI",
    "IWMO":"IWMO.MI","XDEM":"XDEM.MI","QDVA":"QDVA.DE","IEMO":"IEMO.MI","MCEU":"MCEU.MI",
    "IWVL":"IWVL.MI","XDEV":"XDEV.MI","IEVL":"IEVL.MI","QDVI":"QDVI.DE","VCEU":"VCEU.MI",
    "QDVB":"QDVB.DE","XDEQ":"XDEQ.MI","QCEU":"QCEU.MI","IAPD.MI":"IAPD.MI","VHYA.MI":"VHYA.MI"
}
COST = 0.001
PAC_MONTHS = 24
HORIZONS = [1, 3, 5, 10, 15]
CAPITAL = 100.0

def first_session_on_or_after(index, date):
    pos = index.searchsorted(pd.Timestamp(date))
    return None if pos >= len(index) else index[pos]

def midmonth_session(index, month_date):
    # Acquisto dal giorno 15: se non è seduta, prima seduta successiva.
    target = pd.Timestamp(month_date).replace(day=15)
    pos = index.searchsorted(target)
    return None if pos >= len(index) else index[pos]

def portfolio_path(price, start_pos, horizon_years, pac):
    idx = price.index
    start = idx[start_pos]
    end_target = start + pd.DateOffset(years=horizon_years)
    end_pos = idx.searchsorted(end_target, side="right") - 1
    if end_pos <= start_pos:
        return None
    dates = idx[start_pos:end_pos + 1]
    px = price.iloc[start_pos:end_pos + 1].astype(float)
    if len(px) < 2:
        return None

    cash = CAPITAL
    units = 0.0
    nav = []
    # Buy & Hold investe subito l'intero capitale; PAC investe in 24 rate a metà mese.
    if not pac:
        units = (CAPITAL * (1 - COST)) / float(px.iloc[0])
        cash = 0.0
    else:
        installment = CAPITAL / PAC_MONTHS
        scheduled = []
        for month in range(PAC_MONTHS):
            d = start + pd.DateOffset(months=month)
            buy_date = midmonth_session(idx, d)
            if buy_date is not None and buy_date <= dates[-1]:
                scheduled.append(buy_date)
        # Se il giorno 15 non è di Borsa, si usa la prima seduta successiva.
        scheduled = list(dict.fromkeys(scheduled))
        if len(scheduled) < PAC_MONTHS:
            return None
        buys = set(scheduled)
    for d, p in px.items():
        if pac and d in buys:
            amount = installment
            cash -= amount
            units += amount * (1 - COST) / float(p)
        nav.append(units * float(p) + cash)
    curve = pd.Series(nav, index=dates, dtype=float)
    peak = curve.cummax()
    mdd = float((curve / peak - 1).min())
    final = float(curve.iloc[-1])
    years = max((dates[-1] - dates[0]).days / 365.25, 0.01)
    cagr = (final / CAPITAL) ** (1 / years) - 1
    return {"final_value": final, "cagr": cagr, "maxdd": mdd,
            "start": dates[0].strftime("%Y-%m-%d"), "end": dates[-1].strftime("%Y-%m-%d")}

def clean_series(s):
    s = s.dropna().astype(float)
    s = s[s > 0]
    # Mantiene tutte le osservazioni: non si cancellano sedute per soglie arbitrarie.
    # Le variazioni >25% sono segnalate per audit ma restano nei calcoli finché verificate.
    moves = s.pct_change().abs()
    bad = moves[moves > 0.25]
    return s, [d.strftime("%Y-%m-%d") for d in bad.index]

def main():
    rows = list(csv.DictReader(open("data/factor_universe.csv", encoding="utf-8-sig")))
    eligible, excluded = [], []
    for row in rows:
        ticker = row["ticker"]
        status = row.get("verification_status", "").lower()
        if "da verificare" in status:
            excluded.append({"ticker": ticker, "name": row["name"], "reason": "Listing/classe indicato come da verificare nel catalogo"})
            continue
        symbol = MAP.get(ticker, MAP.get(ticker.split(".")[0]))
        if not symbol:
            excluded.append({"ticker": ticker, "name": row["name"], "reason": "Mapping Yahoo Finance non validato"})
            continue
        eligible.append((symbol, row))

    symbols = sorted(set(s for s, _ in eligible))
    raw = yf.download(symbols, period="max", interval="1d", auto_adjust=True,
                      progress=False, threads=True, group_by="ticker")
    results = []
    for symbol, row in eligible:
        try:
            if isinstance(raw.columns, pd.MultiIndex):
                if symbol in raw.columns.get_level_values(0):
                    s = raw[symbol]["Close"]
                elif symbol in raw.columns.get_level_values(1):
                    s = raw["Close"][symbol]
                else:
                    raise KeyError(symbol)
            else:
                s = raw["Close"]
            price, anomalies = clean_series(s)
        except Exception as exc:
            excluded.append({"ticker": row["ticker"], "name": row["name"], "reason": "Prezzi non disponibili: " + str(exc)[:120]})
            continue
        if len(price) < 30:
            excluded.append({"ticker": row["ticker"], "name": row["name"], "reason": "Meno di 30 sedute valide"})
            continue

        by_horizon = {}
        for years in HORIZONS:
            if years * 12 < PAC_MONTHS:
                by_horizon[str(years) + "y"] = None
                continue
            last_start = price.index[-1] - pd.DateOffset(years=years)
            month_starts = pd.date_range(price.index[0].normalize(), last_start, freq="MS")
            cohorts = []
            for month_start in month_starts:
                start = first_session_on_or_after(price.index, month_start)
                if start is None:
                    continue
                pos = price.index.get_loc(start)
                pac_result = portfolio_path(price, pos, years, True)
                bh_result = portfolio_path(price, pos, years, False)
                if pac_result and bh_result:
                    cohorts.append({
                        "start": pac_result["start"], "end": pac_result["end"],
                        "pac_cagr": pac_result["cagr"], "buy_hold_cagr": bh_result["cagr"],
                        "excess_cagr": pac_result["cagr"] - bh_result["cagr"],
                        "pac_maxdd": pac_result["maxdd"], "buy_hold_maxdd": bh_result["maxdd"],
                        "pac_final": pac_result["final_value"], "buy_hold_final": bh_result["final_value"]
                    })
            if cohorts:
                df = pd.DataFrame(cohorts)
                by_horizon[str(years) + "y"] = {
                    "samples": int(len(df)),
                    "pac_median_cagr": round(float(df.pac_cagr.median()), 6),
                    "buy_hold_median_cagr": round(float(df.buy_hold_cagr.median()), 6),
                    "median_excess_cagr": round(float(df.excess_cagr.median()), 6),
                    "pac_win_rate": round(float((df.excess_cagr > 0).mean()), 4),
                    "pac_median_maxdd": round(float(df.pac_maxdd.median()), 6),
                    "buy_hold_median_maxdd": round(float(df.buy_hold_maxdd.median()), 6),
                    "pac_median_final_100": round(float(df.pac_final.median()), 4),
                    "buy_hold_median_final_100": round(float(df.buy_hold_final.median()), 4),
                    "cohorts": cohorts
                }
            else:
                by_horizon[str(years) + "y"] = None

        if not any(by_horizon.values()):
            excluded.append({"ticker": row["ticker"], "name": row["name"], "reason": "Nessun orizzonte completo disponibile"})
            continue
        results.append({
            "ticker": row["ticker"], "symbol": symbol, "name": row["name"],
            "category": row["category"], "geography": row["geography"],
            "first_date": price.index[0].strftime("%Y-%m-%d"),
            "last_date": price.index[-1].strftime("%Y-%m-%d"),
            "observations": int(len(price)), "removed_outlier_sessions": len(anomalies),
            "outlier_dates": anomalies, "horizons": by_horizon
        })

    if not results:
        raise RuntimeError("Nessun ETF con dati sufficienti: non pubblico un feed vuoto.")

    # Aggregati per famiglia: ogni osservazione è una coppia ETF/coorte, non un ETF sintetico.
    family = {}
    for category in sorted(set(a["category"] for a in results)):
        family[category] = {}
        subset = [a for a in results if a["category"] == category]
        for h in HORIZONS:
            key = f"{h}y"
            etf_stats = [a["horizons"][key] for a in subset if a["horizons"].get(key)]
            if etf_stats:
                d = pd.DataFrame(etf_stats)
                family[category][key] = {
                    "etfs": len(etf_stats),
                    "samples": int(d.samples.sum()),
                    "pac_median_cagr": round(float(d.pac_median_cagr.median()), 6),
                    "buy_hold_median_cagr": round(float(d.buy_hold_median_cagr.median()), 6),
                    "median_excess_cagr": round(float(d.median_excess_cagr.median()), 6),
                    "pac_win_rate": round(float(d.pac_win_rate.median()), 4),
                    "pac_median_maxdd": round(float(d.pac_median_maxdd.median()), 6),
                    "buy_hold_median_maxdd": round(float(d.buy_hold_median_maxdd.median()), 6)
                }
            else:
                family[category][key] = None

    output = {
        "updated": pd.Timestamp.now("UTC").isoformat(),
        "capital": CAPITAL, "pac_months": PAC_MONTHS, "installments": PAC_MONTHS, "purchase_day": 15,
        "transaction_cost": COST, "cash_return": 0,
        "methodology": {
            "comparison": "PAC mensile di 24 rate contro investimento immediato dell'intero capitale; stesso capitale iniziale e stessa coorte di partenza.",
            "pac": "24 acquisti mensili uguali, ciascuno dal giorno 15 (o prima seduta successiva); nessun acquisto iniziale a inizio mese. Dopo la 24a rata il capitale resta investito.",
            "buy_hold": "100% del capitale investito alla prima seduta disponibile.",
            "cash": "La liquidità non ancora investita dal PAC rende 0%; nessun rendimento monetario attribuito.",
            "costs": "Costo ipotetico 0,10% su ogni acquisto; nessuna vendita forzata a fine periodo.",
            "prices": "Yahoo Finance auto_adjust=True; prezzi della quotazione mappata, valuta locale della quotazione.",
            "sampling": "Coorti con partenza mensile; acquisti PAC dal giorno 15; statistiche mediane sulle coorti complete. Le coorti sovrapposte non sono indipendenti.",
            "limitations": "Serie storiche massime disponibili per ciascun ETF; orizzonti 10/15 anni riportati solo se coperti. Le anomalie >25% sono segnalate ma mantenute, in attesa di verifica; mapping/listing non verificati esclusi. Le statistiche per famiglia attribuiscono uguale peso a ciascun ETF, non a ciascuna coorte."
        },
        "universe_count": len(rows), "tested_count": len(results), "excluded_count": len(excluded),
        "horizons": HORIZONS, "assets": results, "families": family, "excluded": excluded
    }
    Path("data").mkdir(exist_ok=True)
    Path("data/pac_analysis.json").write_text(json.dumps(output, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
    print(f"PAC analysis: {len(results)}/{len(rows)} ETF testati; {len(excluded)} esclusi.")
    for a in results:
        available = ", ".join(k for k,v in a["horizons"].items() if v)
        print(a["ticker"], a["first_date"], a["last_date"], available)
    for e in excluded:
        print("EXCLUDED", e["ticker"], e["reason"])

if __name__ == "__main__":
    main()
