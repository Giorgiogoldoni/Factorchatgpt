import csv, json
from pathlib import Path
import numpy as np
import pandas as pd
import yfinance as yf

MAP = {
    "SPEQ":"SPEQ.MI","MWEQ":"MWEQ.MI","MEEQ":"MEEQ.MI","IEWQ":"IEWQ.MI","WELE":"WELE.MI",
    "IWMO":"IWMO.MI","XDEM":"XDEM.MI","QDVA":"QDVA.DE","IEMO":"IEMO.MI","MCEU":"MCEU.MI",
    "IWVL":"IWVL.MI","XDEV":"XDEV.MI","IEVL":"IEVL.MI","QDVI":"QDVI.DE","VCEU":"VCEU.MI",
    "QDVB":"QDVB.DE","XDEQ":"XDEQ.MI","QCEU":"QCEU.MI","IAPD.MI":"IAPD.MI","VHYA.MI":"VHYA.MI"
}
COST = 0.001
PAC_DURATIONS = [3, 6, 12, 18, 24, 36]
HORIZONS = [2, 3, 5, 10, 15]
CAPITAL = 100.0

def first_session_on_or_after(index, date):
    pos = index.searchsorted(pd.Timestamp(date))
    return None if pos >= len(index) else index[pos]

def midmonth_session(index, month_date):
    target = pd.Timestamp(month_date).replace(day=15)
    pos = index.searchsorted(target)
    return None if pos >= len(index) else index[pos]

def xirr(flows):
    flows = [(pd.Timestamp(d), float(v)) for d, v in flows if v != 0]
    if len(flows) < 2 or not any(v < 0 for _, v in flows) or not any(v > 0 for _, v in flows):
        return None
    origin = min(d for d, _ in flows)
    years = np.array([(d - origin).days / 365.25 for d, _ in flows], dtype=float)
    values = np.array([v for _, v in flows], dtype=float)
    def npv(rate):
        return float(np.sum(values / np.power(1.0 + rate, years)))
    lo, hi = -0.9999, 10.0
    flo, fhi = npv(lo), npv(hi)
    while flo * fhi > 0 and hi < 1_000_000:
        hi = hi * 2 + 1
        fhi = npv(hi)
    if flo * fhi > 0:
        return None
    for _ in range(160):
        mid = (lo + hi) / 2
        fm = npv(mid)
        if abs(fm) < 1e-10:
            return float(mid)
        if flo * fm <= 0:
            hi, fhi = mid, fm
        else:
            lo, flo = mid, fm
    return float((lo + hi) / 2)

def portfolio_path(price, start_pos, horizon_years, pac_months=None):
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

    cash, units = CAPITAL, 0.0
    flows = []
    buys = {}
    if pac_months is None:
        units = CAPITAL * (1 - COST) / float(px.iloc[0])
        cash = 0.0
        flows.append((dates[0], -CAPITAL))
    else:
        installment = CAPITAL / pac_months
        scheduled = []
        for month in range(pac_months):
            buy_date = midmonth_session(idx, start + pd.DateOffset(months=month))
            if buy_date is None or buy_date > dates[-1]:
                return None
            scheduled.append(buy_date)
        if len(set(scheduled)) != pac_months:
            return None
        for d in scheduled:
            buys[d] = installment
            flows.append((d, -installment))

    nav = []
    for d, p in px.items():
        if pac_months is not None and d in buys:
            amount = buys[d]
            cash -= amount
            units += amount * (1 - COST) / float(p)
        nav.append(units * float(p) + cash)
    curve = pd.Series(nav, index=dates, dtype=float)
    final = float(curve.iloc[-1])
    flows.append((dates[-1], final))
    irr = xirr(flows)
    peak = curve.cummax()
    mdd = float((curve / peak - 1).min())
    years = max((dates[-1] - dates[0]).days / 365.25, 0.01)
    cagr = (final / CAPITAL) ** (1 / years) - 1
    return {"final_value": final, "cagr": cagr, "xirr": irr, "maxdd": mdd,
            "start": dates[0].strftime("%Y-%m-%d"), "end": dates[-1].strftime("%Y-%m-%d")}

def summarize(cohorts, duration):
    df = pd.DataFrame(cohorts)
    pac_irr = df["pac_xirr"].dropna()
    bh_irr = df["buy_hold_xirr"].dropna()
    excess_irr = df["excess_xirr"].dropna()
    return {
        "duration_months": duration, "samples": int(len(df)),
        "pac_median_xirr": round(float(pac_irr.median()), 6) if len(pac_irr) else None,
        "buy_hold_median_xirr": round(float(bh_irr.median()), 6) if len(bh_irr) else None,
        "median_excess_xirr": round(float(excess_irr.median()), 6) if len(excess_irr) else None,
        "pac_xirr_win_rate": round(float((excess_irr > 0).mean()), 4) if len(excess_irr) else None,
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

def clean_series(s):
    s = s.dropna().astype(float)
    s = s[s > 0]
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
            last_start = price.index[-1] - pd.DateOffset(years=years)
            month_starts = pd.date_range(price.index[0].normalize(), last_start, freq="MS")
            bh_cohorts, pac_by_duration = [], {str(m): [] for m in PAC_DURATIONS if m <= years * 12}
            for month_start in month_starts:
                start = first_session_on_or_after(price.index, month_start)
                if start is None:
                    continue
                pos = price.index.get_loc(start)
                bh = portfolio_path(price, pos, years, None)
                if not bh:
                    continue
                for months in list(pac_by_duration):
                    pac = portfolio_path(price, pos, years, int(months))
                    if not pac:
                        continue
                    pac_by_duration[months].append({
                        "start": pac["start"], "end": pac["end"],
                        "pac_xirr": pac["xirr"], "buy_hold_xirr": bh["xirr"],
                        "excess_xirr": (pac["xirr"] - bh["xirr"]) if pac["xirr"] is not None and bh["xirr"] is not None else None,
                        "pac_cagr": pac["cagr"], "buy_hold_cagr": bh["cagr"],
                        "excess_cagr": pac["cagr"] - bh["cagr"],
                        "pac_maxdd": pac["maxdd"], "buy_hold_maxdd": bh["maxdd"],
                        "pac_final": pac["final_value"], "buy_hold_final": bh["final_value"]
                    })
            for months in PAC_DURATIONS:
                if months <= years * 12:
                    pac_by_duration.setdefault(str(months), [])
            for months, cohorts in pac_by_duration.items():
                if cohorts:
                    pass
            duration_stats = {}
            for months in PAC_DURATIONS:
                if months > years * 12:
                    continue
                cohorts = pac_by_duration.get(str(months), [])
                duration_stats[str(months)] = summarize(cohorts, months) if cohorts else None
            # B&H è identico per ogni durata PAC; lo si calcola una sola volta per coorte di riferimento.
            bh_rows = []
            for month_start in month_starts:
                start = first_session_on_or_after(price.index, month_start)
                if start is None:
                    continue
                bh = portfolio_path(price, price.index.get_loc(start), years, None)
                if bh:
                    bh_rows.append({"xirr": bh["xirr"], "cagr": bh["cagr"], "maxdd": bh["maxdd"], "final": bh["final_value"]})
            if bh_rows:
                bdf = pd.DataFrame(bh_rows)
                bh_summary = {"samples": len(bdf), "median_xirr": round(float(bdf.xirr.dropna().median()), 6) if bdf.xirr.notna().any() else None,
                              "median_cagr": round(float(bdf.cagr.median()), 6), "median_maxdd": round(float(bdf.maxdd.median()), 6),
                              "median_final_100": round(float(bdf.final.median()), 4)}
            else:
                bh_summary = None
            by_horizon[f"{years}y"] = {"buy_hold": bh_summary, "pac_durations": duration_stats}

        if not any(v and any(x for x in v["pac_durations"].values()) for v in by_horizon.values()):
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

    family = {}
    for category in sorted(set(a["category"] for a in results)):
        family[category] = {}
        subset = [a for a in results if a["category"] == category]
        for years in HORIZONS:
            key = f"{years}y"
            available = [a["horizons"][key] for a in subset if a["horizons"].get(key)]
            if not available:
                family[category][key] = None
                continue
            bh = [x["buy_hold"] for x in available if x["buy_hold"]]
            bdf = pd.DataFrame(bh) if bh else pd.DataFrame()
            pac_aggregates = {}
            for months in PAC_DURATIONS:
                records = [x["pac_durations"].get(str(months)) for x in available if x["pac_durations"].get(str(months))]
                if records:
                    d = pd.DataFrame(records)
                    pac_aggregates[str(months)] = {
                        "etfs": len(records), "samples": int(d.samples.sum()),
                        "pac_median_xirr": round(float(d.pac_median_xirr.dropna().median()), 6) if d.pac_median_xirr.notna().any() else None,
                        "buy_hold_median_xirr": round(float(d.buy_hold_median_xirr.dropna().median()), 6) if d.buy_hold_median_xirr.notna().any() else None,
                        "median_excess_xirr": round(float(d.median_excess_xirr.dropna().median()), 6) if d.median_excess_xirr.notna().any() else None,
                        "pac_xirr_win_rate": round(float(d.pac_xirr_win_rate.dropna().median()), 4) if d.pac_xirr_win_rate.notna().any() else None,
                        "pac_median_cagr": round(float(d.pac_median_cagr.median()), 6),
                        "buy_hold_median_cagr": round(float(d.buy_hold_median_cagr.median()), 6),
                        "median_excess_cagr": round(float(d.median_excess_cagr.median()), 6),
                        "pac_win_rate": round(float(d.pac_win_rate.median()), 4),
                        "pac_median_maxdd": round(float(d.pac_median_maxdd.median()), 6),
                        "buy_hold_median_maxdd": round(float(d.buy_hold_median_maxdd.median()), 6)
                    }
                else:
                    pac_aggregates[str(months)] = None
            family[category][key] = {
                "etfs": len(available), "buy_hold": {
                    "median_xirr": round(float(bdf.median_xirr.dropna().median()), 6) if not bdf.empty and bdf.median_xirr.notna().any() else None,
                    "median_cagr": round(float(bdf.median_cagr.median()), 6) if not bdf.empty else None,
                    "median_maxdd": round(float(bdf.median_maxdd.median()), 6) if not bdf.empty else None
                }, "pac_durations": pac_aggregates
            }

    output = {
        "updated": pd.Timestamp.now("UTC").isoformat(), "capital": CAPITAL,
        "pac_months": 24, "pac_durations": PAC_DURATIONS, "installments": PAC_DURATIONS,
        "purchase_day": 15, "transaction_cost": COST, "cash_return": 0,
        "methodology": {
            "comparison": "PAC a 3, 6, 12, 18, 24 e 36 mesi contro investimento immediato Buy & Hold; stesso capitale e stesse coorti mensili di partenza.",
            "pac": "Rate mensili uguali; ogni acquisto avviene dal giorno 15 del mese (o prima seduta successiva). Nessun acquisto iniziale a inizio mese. Il capitale non ancora investito resta liquido a rendimento zero.",
            "buy_hold": "100% del capitale investito alla prima seduta disponibile della coorte.",
            "cash": "Liquidità PAC remunerata allo 0%; capitale complessivo normalizzato a 100.",
            "costs": "Costo ipotetico 0,10% su ciascun acquisto; nessuna vendita forzata a fine periodo.",
            "returns": "XIRR calcolato sui flussi datati (rate PAC negative e valore finale positivo); CAGR del capitale complessivo riportato solo come metrica accessoria.",
            "prices": "Yahoo Finance auto_adjust=True; prezzi della quotazione mappata, valuta locale della quotazione.",
            "sampling": "Coorti con partenza mensile; ogni durata PAC è confrontata con Buy & Hold sulla stessa coorte. Le coorti sovrapposte non sono indipendenti.",
            "limitations": "Orizzonti 10/15 anni solo se coperti. Le variazioni giornaliere oltre il 25% sono segnalate ma mantenute finché non verificate; mapping/listing non verificati esclusi. Aggregati per famiglia: mediana delle statistiche dei singoli ETF, peso uguale per ETF."
        },
        "universe_count": len(rows), "tested_count": len(results), "excluded_count": len(excluded),
        "horizons": HORIZONS, "assets": results, "families": family, "excluded": excluded
    }
    Path("data").mkdir(exist_ok=True)
    Path("data/pac_analysis.json").write_text(json.dumps(output, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
    print(f"PAC analysis: {len(results)}/{len(rows)} ETF testati; {len(excluded)} esclusi.")
    for a in results:
        print(a["ticker"], a["first_date"], a["last_date"])
    for e in excluded:
        print("EXCLUDED", e["ticker"], e["reason"])

if __name__ == "__main__":
    main()
