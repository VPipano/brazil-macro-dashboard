"""
Step 1 of the refresh: pull every raw series, build the derived series, write
docs/data/data.json. If a source fails, the last good copy of that series is
kept and marked stale, so one outage never blanks the dashboard.
"""
import datetime as dt
import json
import os
import sys
import traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config as C          # noqa: E402
import sources as S         # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "docs", "data")
DATA_FILE = os.path.join(DATA, "data.json")


def now_utc():
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()


def load_previous():
    try:
        with open(DATA_FILE, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def fetch_raw(key, spec, previous):
    k = spec["kind"]
    if k == "sgs":
        return S.sgs(spec["code"], C.START_YEAR, daily=spec.get("daily", False))
    if k == "sidra":
        return S.sidra(spec["table"], spec["variable"], spec.get("extra", ""), spec.get("expect_name"))
    if k == "fred":
        return S.fred(spec["code"], C.START_YEAR)
    if k == "focus":
        return S.focus_ipca_12m()
    if k == "wb":
        return S.worldbank(spec["country"], spec["code"], C.START_YEAR, spec.get("month", 7), spec.get("scale", 1.0))
    if k == "b3":
        # Incremental: a full history costs ~27 calls, so after the first run only refresh the last 2 years.
        this_year = dt.date.today().year
        prev = (previous or {}).get("series", {}).get(key, {}).get("points") or []
        if prev and prev[0][0] < f"{this_year - 2}-01-01":
            pts, meta = S.b3_ibovespa([this_year - 1, this_year])
            merged = {d: v for d, v in prev if d < f"{this_year - 1}-01-01"}
            merged.update(dict(pts))
            return sorted(merged.items()), meta
        return S.b3_ibovespa(range(C.START_YEAR, this_year + 1))
    raise ValueError(k)


# ---------------------------------------------------------------- transforms
def monthly(points, how="last"):
    buckets = {}
    for d, v in points:
        buckets.setdefault(d[:7] + "-01", []).append(v)
    return sorted((m, (vs[-1] if how == "last" else sum(vs) / len(vs))) for m, vs in buckets.items())


def shift_year(d, years=-1):
    return f"{int(d[:4]) + years:04d}{d[4:]}"


def pct_change(points, lag_months):
    idx = dict(points)
    out = []
    for d, v in points:
        y, m = int(d[:4]), int(d[5:7])
        m0 = m - lag_months
        y0 = y + (m0 - 1) // 12
        m0 = (m0 - 1) % 12 + 1
        prev = idx.get(f"{y0:04d}-{m0:02d}-01")
        if prev:
            out.append((d, (v / prev - 1) * 100))
    return out


def chain_index(pct_points, base=100.0):
    out, level = [], base
    for d, p in pct_points:
        level *= 1 + p / 100
        out.append((d, level))
    return out


def combine(a, b, fn):
    bi = dict(b)
    return [(d, fn(v, bi[d])) for d, v in a if d in bi]


def rebase_avg(points, start="2000-01-01"):
    vals = [v for d, v in points if d >= start]
    avg = sum(vals) / len(vals)
    return [(d, v / avg * 100) for d, v in points]


def target_band():
    lo, hi, mid = [], [], []
    for y in range(C.START_YEAR, dt.date.today().year + 1):
        t, tol = C.INFLATION_TARGETS.get(y, C.TARGET_FROM_2024)
        for m in range(1, 13):
            d = f"{y}-{m:02d}-01"
            if d > dt.date.today().isoformat():
                break
            lo.append((d, t - tol)); hi.append((d, t + tol)); mid.append((d, t))
    return lo, hi, mid


def derive(raw):
    """raw: key -> list of (date, value). Returns dict of derived key -> (points, meta)."""
    D = {}

    def add(key, pts, label, unit, freq, source, note, deps):
        D[key] = (pts, dict(label=label, unit=unit, freq=freq, source=source, transform=note, derived_from=deps))

    have = lambda *ks: all(raw.get(k) for k in ks)   # noqa: E731

    if have("ipca_m"):
        raw["_ipca_idx"] = chain_index(raw["ipca_m"])
    if have("us_cpi"):
        add("us_cpi_yoy", pct_change(raw["us_cpi"], 12), "US CPI inflation, 12-month change", "% y/y", "Monthly",
            C.RAW["us_cpi"]["source"], "y/y % change of CPIAUCSL index", ["us_cpi"])

    # PPP
    if have("ptax_m", "_ipca_idx", "us_cpi"):
        ratio = combine(raw["_ipca_idx"], raw["us_cpi"], lambda a, b: a / b)
        raw_ppp = combine(raw["ptax_m"], ratio, lambda s, r: r)     # aligned price ratio
        gap0 = combine(raw["ptax_m"], raw_ppp, lambda s, r: s / r)
        k = sum(v for _, v in gap0) / len(gap0)                      # average S/ratio = normalising constant
        implied = [(d, r * k) for d, r in raw_ppp]
        add("ppp_implied", implied, "Relative-PPP implied rate", "BRL per USD", "Monthly",
            "Computed from BCB PTAX (3698), IBGE IPCA (433), BLS CPI (CPIAUCSL)",
            "PTAX-average-scaled ratio of IPCA index to US CPI index (average gap since 2000 = 0)",
            ["ptax_m", "ipca_m", "us_cpi"])
        add("ppp_gap", combine(raw["ptax_m"], implied, lambda s, p: (s / p - 1) * 100),
            "Real undervaluation vs relative PPP", "%", "Monthly", "Computed",
            "(PTAX ÷ relative-PPP rate − 1) × 100; positive = BRL weaker than PPP implies",
            ["ptax_m", "ppp_implied"])
    # RER
    if have("ptax_m", "_ipca_idx", "us_cpi"):
        rer = combine(combine(raw["ptax_m"], raw["us_cpi"], lambda s, p: s * p), raw["_ipca_idx"], lambda x, p: x / p)
        add("rer_own", rebase_avg(rer), "Bilateral real exchange rate BRL/USD (own calculation)",
            "Index, avg 2000–latest = 100", "Monthly", "Computed from BCB PTAX, IBGE IPCA, BLS CPI",
            "PTAX × US CPI ÷ IPCA index, rebased", ["ptax_m", "us_cpi", "ipca_m"])
    for k in ("rer_bcb_usd", "reer_bcb"):
        if have(k):
            add(k + "_rb", rebase_avg(raw[k]), C.RAW[k]["label"], "Index, avg 2000–latest = 100", "Monthly",
                C.RAW[k]["source"], "Rebased from Jun 1994=100 to 2000–latest average = 100", [k])
    # GDP in dollars: sum of the last 4 quarters
    def add_months(d, k):
        y, m = int(d[:4]), int(d[5:7]) - 1 + k
        return f"{y + m // 12:04d}-{m % 12 + 1:02d}-01"

    if have("gdp_br_nom", "ptax_m"):
        q, fx, out = dict(raw["gdp_br_nom"]), dict(raw["ptax_m"]), []
        for d in sorted(q):
            quarters = [add_months(d, -3 * k) for k in range(4)]
            months = [add_months(d, k) for k in range(-9, 3)]
            if all(x in q for x in quarters) and all(m in fx for m in months):
                brl = sum(q[x] for x in quarters)                    # BRL millions, 4 quarters
                out.append((d, brl / (sum(fx[m] for m in months) / 12) / 1000))
        add("gdp_br_usd", out, "Brazil nominal GDP in USD", "USD billions", "Quarterly (rolling 4 quarters)",
            "Computed from IBGE SIDRA 1846 and BCB PTAX (SGS 3698)",
            "Sum of last 4 quarters of nominal GDP in BRL ÷ average PTAX over the same 12 months", ["gdp_br_nom", "ptax_m"])
    if have("us_gdp_nom"):
        q, out = dict(raw["us_gdp_nom"]), []
        for d in sorted(q):
            quarters = [add_months(d, -3 * k) for k in range(4)]
            if all(x in q for x in quarters):
                out.append((d, sum(q[x] for x in quarters) / 4))
        add("gdp_us_usd", out, "US nominal GDP in USD", "USD billions", "Quarterly (rolling 4 quarters)",
            C.RAW["us_gdp_nom"]["source"], "Average of the annualized quarterly level over the last 4 quarters", ["us_gdp_nom"])
    # Inflation band
    lo, hi, _ = target_band()
    add("target_lo", lo, "Brazil inflation target band, lower (CMN)", "% y/y", "Annual target", "CMN / Banco Central do Brasil",
        "Target minus tolerance", [])
    add("target_hi", hi, "Brazil inflation target band, upper (CMN)", "% y/y", "Annual target", "CMN / Banco Central do Brasil",
        "Target plus tolerance", [])
    # Rates
    if have("selic"):
        raw["selic_m"] = monthly(raw["selic"], "last")
        add("selic_m", raw["selic_m"], "Brazil Selic target (end of month)", "% per year", "Monthly (from daily)",
            C.RAW["selic"]["source"], "Last daily value in each month", ["selic"])
    fisher = lambda i, p: ((1 + i / 100) / (1 + p / 100) - 1) * 100   # noqa: E731
    if have("selic_m", "focus_ipca12m"):
        add("real_exante_br", combine(raw["selic_m"], monthly(raw["focus_ipca12m"]), fisher),
            "Brazil real rate (Selic − expected inflation)", "% per year", "Monthly", "Computed from BCB SGS 432 and Focus survey",
            "(1+Selic)/(1+Focus 12m IPCA median)−1", ["selic", "focus_ipca12m"])
    if have("selic_m", "ipca_12m"):
        add("real_expost_br", combine(raw["selic_m"], raw["ipca_12m"], fisher), "Brazil real rate, ex-post",
            "% per year", "Monthly", "Computed from BCB SGS 432 and 13522", "(1+Selic)/(1+IPCA 12m)−1",
            ["selic", "ipca_12m"])
    if have("fedfunds", "us_expinf1y"):
        add("real_exante_us", combine(raw["fedfunds"], raw["us_expinf1y"], fisher), "US real rate (fed funds − expected inflation)",
            "% per year", "Monthly", "Computed from FRED FEDFUNDS and EXPINF1YR", "(1+FF)/(1+expected inflation)−1",
            ["fedfunds", "us_expinf1y"])
    if have("fedfunds") and "us_cpi_yoy" in D:
        add("real_expost_us", combine(raw["fedfunds"], D["us_cpi_yoy"][0], fisher), "US real rate, ex-post",
            "% per year", "Monthly", "Computed from FRED FEDFUNDS and CPIAUCSL", "(1+FF)/(1+CPI y/y)−1",
            ["fedfunds", "us_cpi"])
    # Equity
    if have("ibov", "ptax_d"):
        add("ibov_usd", combine(raw["ibov"], raw["ptax_d"], lambda p, s: p / s), "Ibovespa in USD",
            "Points ÷ BRL per USD", "Daily", "Computed from B3 Ibovespa and BCB PTAX (SGS 1)",
            "Ibovespa close ÷ same-day PTAX selling rate", ["ibov", "ptax_d"])
    return D


def main():
    previous = load_previous()
    prev_series = (previous or {}).get("series", {})
    raw, out, status = {}, {}, {}
    started = now_utc()

    for key, spec in C.RAW.items():
        try:
            pts, meta = fetch_raw(key, spec, previous)
            raw[key] = pts
            status[key] = {"ok": True, "fetched_at": now_utc(), "n": len(pts)}
            out[key] = dict(points=[[d, round(v, 6)] for d, v in pts], **{k: spec[k] for k in
                            ("label", "unit", "freq", "source")}, kind=spec["kind"], stale=False, **meta)
            print(f"[ok]   {key:16s} {len(pts):6d} obs, latest {pts[-1][0]} = {pts[-1][1]}")
        except Exception as e:                                    # keep last good copy
            msg = f"{type(e).__name__}: {e}"
            status[key] = {"ok": False, "error": msg[:400], "at": now_utc()}
            print(f"[FAIL] {key:16s} {msg}")
            traceback.print_exc(limit=1)
            if key in prev_series:
                out[key] = dict(prev_series[key], stale=True)
                raw[key] = [tuple(p) for p in prev_series[key]["points"]]

    for key, (pts, meta) in derive(raw).items():
        stale = any(out.get(d, {}).get("stale") for d in meta["derived_from"])
        out[key] = dict(points=[[d, round(v, 6)] for d, v in pts], derived=True, stale=stale, **meta)

    for s in out.values():
        if s["points"]:
            s["latest_date"], s["latest_value"] = s["points"][-1]

    n_ok = sum(1 for s in status.values() if s["ok"])
    doc = {
        "generated_at": now_utc() if n_ok else (previous or {}).get("generated_at"),
        "attempted_at": started,
        "focus_country": C.FOCUS_COUNTRY,
        "benchmark_country": C.BENCHMARK_COUNTRY,
        "start_year": C.START_YEAR,
        "insights_enabled": C.INSIGHTS_ENABLED,
        "fetch_status": status,
        "panels": C.PANELS,
        "series": out,
    }
    os.makedirs(DATA, exist_ok=True)
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, separators=(",", ":"))
    print(f"\n{n_ok}/{len(C.RAW)} raw series fetched; wrote {DATA_FILE}")
    return n_ok, len(C.RAW)


if __name__ == "__main__":
    ok, total = main()
    sys.exit(0 if ok > 0 else 1)
