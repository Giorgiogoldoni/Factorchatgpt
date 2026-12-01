#!/usr/bin/env python3
"""ETF-level momentum research proxy. NOT a constituent-level MSCI index replication."""
import json, os, sys
from datetime import datetime, timezone
import numpy as np
import pandas as pd

try:
    import yfinance as yf
except ImportError:
    print("Missing yfinance dependency"); sys.exit(2)

ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT=os.path.join(ROOT,"data","momentum_audit.json")
UNIVERSE=[
 ("SPEQ.MI","Equal Weight US"),("MWEQ.MI","Equal Weight World"),("MEEQ.MI","Equal Weight Europe"),
 ("IEWQ.MI","Equal Weight Nasdaq"),("WELE.MI","Equal Weight US ESG"),
 ("IWMO.MI","World Momentum"),("XDEM.MI","World Momentum"),("QDVA.DE","USA Momentum"),
 ("IEMO.MI","Europe Momentum"),("MCEU.MI","Europe Momentum"),
 ("IWVL.MI","World Value"),("XDEV.MI","World Value"),("IEVL.MI","Europe Value"),
 ("QDVI.DE","USA Value"),("VCEU.MI","Europe Value"),
 ("IWQU.MI","World Quality"),("XDEQ.MI","World Quality"),("QDVB.DE","USA Quality"),("QCEU.MI","Europe Quality"),
]
BENCH={"IWMO.MI":"IWMO","SWDA.MI":"MSCI World proxy"}
TICKERS=[x[0] for x in UNIVERSE]+["IWMO.MI","SWDA.MI"]
START="2013-01-01"
def download():
    raw=yf.download(TICKERS,start=START,auto_adjust=True,progress=False,threads=True)
    if raw.empty: raise RuntimeError("Yahoo Finance returned empty dataset")
    close=raw["Close"]
    if isinstance(close,pd.Series): close=close.to_frame()
    close=close.dropna(axis=1,how="all").sort_index()
    close=close.loc[~close.index.duplicated(keep="last")]
    # Use only data dates <= UTC date; prevent forward-dated records.
    close=close.loc[close.index.date <= datetime.now(timezone.utc).date()]
    return close
def monthly_prices(close):
    return close.resample("ME").last().dropna(how="all")
def momentum_scores(monthly):
    # At rebalance month-end t, signal uses t-1 close (excluding most recent month)
    p=monthly.shift(1)
    r6=p/p.shift(6)-1
    r12=p/p.shift(12)-1
    # weekly local price return volatility; approximate from daily series, annualize 252
    daily=close_global.pct_change()
    vol=daily.resample("ME").std().rolling(36,min_periods=18).mean()*np.sqrt(252)
    vol=vol.reindex(monthly.index).shift(1)
    ra6=r6/vol
    ra12=r12/vol
    z6=ra6.sub(ra6.mean(axis=1),axis=0).div(ra6.std(axis=1).replace(0,np.nan),axis=0)
    z12=ra12.sub(ra12.mean(axis=1),axis=0).div(ra12.std(axis=1).replace(0,np.nan),axis=0)
    combo=(.5*z6+.5*z12)
    z=combo.sub(combo.mean(axis=1),axis=0).div(combo.std(axis=1).replace(0,np.nan),axis=0).clip(-3,3)
    score=np.where(z>0,1+z,1/(1-z))
    score=pd.DataFrame(score,index=z.index,columns=z.columns)
    return r6,r12,vol,z,score
def compute(close):
    global close_global
    close_global=close
    m=monthly_prices(close)
    r6,r12,vol,z,score=momentum_scores(m)
    returns=m.pct_change().fillna(0)
    # Strategy positions are chosen using signal at t, held during t+1. Shift portfolio returns.
    candidates=[x for x in close.columns if x not in ("IWMO.MI","SWDA.MI")]
    # A portfolio of ETFs, not index constituents: methodology proxy explicitly.
    def select(signal, n=1, positive_only=False):
        rows=[]
        for dt in signal.index:
            s=signal.loc[dt].dropna()
            s=s[s.index.isin(candidates)]
            if positive_only: s=s[s>0]
            picks=s.sort_values(ascending=False).head(n).index.tolist()
            rows.append({x:(1/len(picks) if x in picks and picks else 0) for x in candidates})
        return pd.DataFrame(rows,index=signal.index).fillna(0)
    # Models signal ranks:
    m12=r12
    m6=r6
    composite=0.4*z + 0.3*(r6.rank(axis=1,pct=True)-.5)*2 + 0.3*(r12.rank(axis=1,pct=True)-.5)*2
    # MSCI-like score ranks ETF momentum proxy; no official constituents, index construction/caps.
    weights={"MSCI-like ETF proxy":select(score,1),"Momentum 12-1":select(m12,1),
             "Momentum 6-1":select(m6,1),"Composite":select(composite,1)}
    # monthly portfolio returns = weight from month t-1 * month t return
    results={}
    for name,w in weights.items():
        w=w.shift(1).fillna(0)
        pr=(w*returns.reindex(columns=w.columns).fillna(0)).sum(axis=1)
        results[name]=pr
    for b in ["IWMO.MI","SWDA.MI"]:
        if b in returns: results["Buy & Hold "+("IWMO" if b=="IWMO.MI" else "World")]=returns[b]
    # Include date range where signals have full 13m lookback, data-valid models.
    perf=pd.DataFrame(results).dropna()
    perf=perf.loc[perf.index >= pd.Timestamp("2015-01-31")]
    def metrics(x):
        x=x.dropna()
        if len(x)<24:return {"months":int(len(x)),"CAGR":None,"volatility":None,"sharpe":None,"max_drawdown":None,"total_return":None}
        wealth=(1+x).cumprod()
        years=len(x)/12
        cagr=float(wealth.iloc[-1]**(1/years)-1)
        volann=float(x.std()*np.sqrt(12))
        sharpe=float((x.mean()*12)/(x.std()*np.sqrt(12))) if x.std()>0 else None
        dd=float((wealth/wealth.cummax()-1).min())
        return {"months":int(len(x)),"CAGR":cagr,"volatility":volann,"sharpe":sharpe,"max_drawdown":dd,"total_return":float(wealth.iloc[-1]-1)}
    stats={k:metrics(perf[k]) for k in perf.columns}
    annual={}
    for y,g in perf.groupby(perf.index.year):
        annual[str(y)]={k:float((1+g[k]).prod()-1) for k in g.columns}
    # Latest ranking across ETFs, only names with a recent valid close.
    latest=score.dropna(how="all").iloc[-1].dropna().sort_values(ascending=False)
    recent=m.iloc[-1]
    holdings=[]
    for ticker,sc in latest.head(15).items():
        holdings.append({"ticker":ticker,"score":float(sc),"mom6":float(r6.iloc[-1].get(ticker,np.nan)) if pd.notna(r6.iloc[-1].get(ticker,np.nan)) else None,
                        "mom12":float(r12.iloc[-1].get(ticker,np.nan)) if pd.notna(r12.iloc[-1].get(ticker,np.nan)) else None,
                        "price":float(recent.get(ticker)) if pd.notna(recent.get(ticker)) else None})
    # Explicit data quality and proxy limitations.
    missing=[t for t in TICKERS if t not in close.columns]
    out={"generated_utc":datetime.now(timezone.utc).isoformat(),"as_of":str(close.index[-1].date()),"start":str(perf.index[0].date()) if len(perf) else None,
         "universe":UNIVERSE,"missing_tickers":missing,"methodology":"ETF-level proxy. Not an MSCI constituent-level reconstruction; monthly signal uses prior month close and return is shifted one month.",
         "metrics":stats,"annual_returns":annual,"latest_rank":holdings,
         "monthly_returns":[{"date":str(d.date()),**{k:float(v) for k,v in row.items()}} for d,row in perf.iterrows()],
         "notes":["Adjusted prices (Yahoo Finance). ETF-level universe; survivorship bias and listing history remain.","Rebalance monthly; signals shifted one month to avoid look-ahead.","Local risk-free subtraction and official MSCI constituent selection/caps/turnover buffers are not replicated.","MSCI official review is quarterly (since Aug 2025) with conditional volatility-triggered reviews; this proxy is monthly and separately labelled."]}
    os.makedirs(os.path.dirname(OUT),exist_ok=True)
    with open(OUT,"w") as f: json.dump(out,f,indent=2,allow_nan=False)
    print("Saved",OUT,"as_of",out["as_of"],"models",len(stats),"tickers_missing",missing)
if __name__=="__main__":
    close=download()
    compute(close)
