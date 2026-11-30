"""
Step 2 of the refresh: check the data against the official sources.

Layer 1 (automatic, every run): fetched OK, values inside plausible ranges,
        latest observation not older than the release calendar allows, and
        recomputations that must match published figures.
Layer 2 (automatic, every run): the latest value of key series is pulled a
        second time through a different official route and compared.
Layer 3 (manual, once): docs/data/manual_check.csv lists every series with
        our latest value and the official page to compare it against.

Writes docs/data/validation.json and docs/data/manual_check.csv.
"""
import csv
import datetime as dt
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config as C                       # noqa: E402
import sources as S                      # noqa: E402
from fetch_data import DATA, DATA_FILE, chain_index, now_utc, pct_change, monthly   # noqa: E402

COUNTRY2 = {"BRA": "BR", "USA": "US"}


def check(results, layer, name, passed, detail, series=None, warn=False):
    status = "pass" if passed else ("warn" if warn else "fail")
    results.append(dict(layer=layer, name=name, status=status, detail=detail, series=series))
    print(f"[{status.upper():4s}] L{layer} {name}: {detail}")


def main():
    with open(DATA_FILE, encoding="utf-8") as f:
        doc = json.load(f)
    series, fetch = doc["series"], doc["fetch_status"]
    today = dt.date.today()
    R = []

    # ---------------- Layer 1
    for key, spec in C.RAW.items():
        s = series.get(key)
        st = fetch.get(key, {})
        if not s or not s.get("points"):
            check(R, 1, f"{key}: data present", False, st.get("error", "no data"), key)
            continue
        check(R, 1, f"{key}: fetched this run", st.get("ok", False),
              "fresh" if st.get("ok") else f"using last good copy ({st.get('error', '')[:120]})", key, warn=True)
        lo, hi = spec["range"]
        vals = [v for _, v in s["points"]]
        bad = [p for p in s["points"] if not (lo <= p[1] <= hi)]
        check(R, 1, f"{key}: values in plausible range [{lo}, {hi}]", not bad,
              f"min {min(vals):.4g}, max {max(vals):.4g}" + (f"; {len(bad)} outside, e.g. {bad[0]}" if bad else ""), key)
        last = dt.date.fromisoformat(s["latest_date"])
        lag = (today - last).days
        check(R, 1, f"{key}: latest observation recent enough", lag <= spec["max_lag_days"],
              f"latest {s['latest_date']} ({lag} days old; allowed {spec['max_lag_days']})", key, warn=True)

    # Recomputations that must match published numbers
    if series.get("ipca_m") and series.get("ipca_12m"):
        idx = chain_index([tuple(p) for p in series["ipca_m"]["points"]])
        mine = dict(pct_change(idx, 12))
        pub = series["ipca_12m"]["points"][-1]
        ok = pub[0] in mine and abs(mine[pub[0]] - pub[1]) <= 0.05
        check(R, 1, "IPCA 12m recomputed from monthly changes (433) matches published 13522", ok,
              f"{pub[0]}: published {pub[1]:.2f}, recomputed {mine.get(pub[0], float('nan')):.2f}", "ipca_12m")
    if series.get("ptax_d") and series.get("ptax_m"):
        avg = dict(monthly([tuple(p) for p in series["ptax_d"]["points"]], "mean"))
        pub = series["ptax_m"]["points"][-1]
        ok = pub[0] in avg and abs(avg[pub[0]] - pub[1]) <= 0.002
        check(R, 1, "PTAX monthly average recomputed from daily (SGS 1) matches SGS 3698", ok,
              f"{pub[0]}: published {pub[1]:.4f}, recomputed {avg.get(pub[0], float('nan')):.4f}", "ptax_m")

    # ---------------- Layer 2: second official route
    for cc in C.CROSS_CHECKS:
        key, alt = cc["series"], cc["alt"]
        s = series.get(key)
        if not s or not s.get("points"):
            check(R, 2, cc["name"], False, "primary series missing", key)
            continue
        try:
            if alt["kind"] == "sgs":
                pts, _ = S.sgs(alt["code"], today.year - 2)
            elif alt["kind"] == "sidra":
                pts, _ = S.sidra(alt["table"], alt["variable"], alt.get("extra", ""), alt.get("expect_name"),
                                 period="last%2024")
            elif alt["kind"] == "bls":
                pts, _ = S.bls_latest(alt["code"])
            other = dict(pts)
            mine = dict(tuple(p) for p in s["points"])
            common = sorted(set(other) & set(mine))
            if not common:
                check(R, 2, cc["name"], False, "no overlapping dates between the two routes", key, warn=True)
                continue
            d = common[-1]
            diff = abs(other[d] - mine[d])
            check(R, 2, cc["name"], diff <= cc["tol"],
                  f"{d}: primary {mine[d]:.3f} vs alternative {other[d]:.3f} (|diff| {diff:.3f}, tol {cc['tol']})", key)
        except Exception as e:
            check(R, 2, cc["name"], False, f"alternative route unavailable: {e}"[:300], key, warn=True)

    # Dollar GDP: our 4-quarter sum ending in Q4 vs World Bank annual current-USD GDP
    for cc in C.GDP_USD_CHECKS:
        s = series.get(cc["series"])
        try:
            wb, _ = S.worldbank(cc["country"], "NY.GDP.MKTP.CD", today.year - 6, month=10, scale=1e-9)
            mine = dict(tuple(p) for p in (s or {}).get("points", []))
            common = sorted(set(dict(wb)) & set(mine))
            if not common:
                check(R, 2, cc["name"], False, "no overlapping year", cc["series"], warn=True)
                continue
            d = common[-1]
            other = dict(wb)[d]
            diff = abs(mine[d] / other - 1) * 100
            check(R, 2, cc["name"], diff <= cc["tol_pct"],
                  f"{d[:4]}: ours {mine[d]:,.0f} vs World Bank {other:,.0f} USD bn ({diff:.1f}% apart, tol {cc['tol_pct']}%)",
                  cc["series"])
        except Exception as e:
            check(R, 2, cc["name"], False, f"World Bank unavailable: {e}"[:300], cc["series"], warn=True)

    # ---------------- Layer 3: manual checklist
    rows = []
    for key, spec in C.RAW.items():
        s = series.get(key) or {}
        url = C.HUMAN_URLS[spec["kind"]].format(code=spec.get("code", ""), table=spec.get("table", ""),
                                                country2=COUNTRY2.get(spec.get("country", ""), ""))
        rows.append(dict(series=key, description=spec["label"], unit=spec["unit"], source=spec["source"],
                         dashboard_latest_date=s.get("latest_date", ""),
                         dashboard_latest_value=s.get("latest_value", ""), official_page=url,
                         official_value_you_see="", matches_yes_no="", checked_by="", checked_on=""))
    with open(os.path.join(DATA, "manual_check.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader(); w.writerows(rows)

    summary = {k: sum(1 for r in R if r["status"] == k) for k in ("pass", "warn", "fail")}
    with open(os.path.join(DATA, "validation.json"), "w", encoding="utf-8") as f:
        json.dump({"validated_at": now_utc(), "data_generated_at": doc.get("generated_at"),
                   "summary": summary, "checks": R}, f, ensure_ascii=False, indent=1)
    print(f"\nValidation: {summary}")
    return summary


if __name__ == "__main__":
    main()
