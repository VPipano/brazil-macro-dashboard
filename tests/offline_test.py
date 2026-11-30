"""
Offline test of the whole pipeline: replaces every network call with fake
responses shaped exactly like the real APIs (formats checked against the live
sources on 2026-11-30), then runs fetch -> validate -> insights.
Values are SYNTHETIC. Output goes to a temp folder, never to docs/data.

    python tests/offline_test.py
"""
import base64
import datetime as dt
import json
import math
import os
import random
import re
import shutil
import sys
import tempfile
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
import sources as S          # noqa: E402
import fetch_data as F       # noqa: E402
import validate as V         # noqa: E402
import insights as I         # noqa: E402

random.seed(1)
TODAY = dt.date.today()


def months(start=2000):
    d = dt.date(start, 1, 1)
    while d <= TODAY - dt.timedelta(days=40):
        yield d
        d = dt.date(d.year + (d.month == 12), d.month % 12 + 1, 1)


def wave(i, base, amp, per=60):
    return base + amp * math.sin(i / per * 2 * math.pi) + random.uniform(-amp / 10, amp / 10)


IPCA_M = {d: round(wave(i, 0.45, 0.35, 40), 2) for i, d in enumerate(months())}


def ipca12():
    out, ms = {}, sorted(IPCA_M)
    for i in range(12, len(ms)):
        out[ms[i]] = round((math.prod(1 + IPCA_M[m] / 100 for m in ms[i - 11:i + 1]) - 1) * 100, 2)
    return out


def sgs_payload(code, a, b):
    if code in (1, 432):
        d, rows = a, []
        while d <= min(b, TODAY):
            if d.weekday() < 5:
                v = 2 + 3.5 * (d.year - 2000) / 26 + 0.3 * math.sin(d.toordinal() / 90) if code == 1 else 10 + 4 * math.sin(d.toordinal() / 700)
                rows.append((d, round(v, 4 if code == 1 else 2)))
            d += dt.timedelta(days=1)
    elif code == 3698:
        daily = {dt.datetime.strptime(r["data"], "%d/%m/%Y").date(): float(r["valor"]) for r in sgs_payload(1, a, b)}
        rows = []
        for m in months():
            vals = [v for k, v in daily.items() if k.year == m.year and k.month == m.month]
            if vals and a <= m <= b:
                rows.append((m, round(sum(vals) / len(vals), 4)))
    elif code == 433:
        rows = [(m, v) for m, v in IPCA_M.items() if a <= m <= b]
    elif code == 13522:
        rows = [(m, v) for m, v in ipca12().items() if a <= m <= b]
    else:
        base = {11752: (100, 15), 11753: (110, 20), 24363: (130, 10), 21082: (3.5, 0.8), 21083: (2.5, 1),
                21084: (4.8, 0.9), 24369: (9, 3)}[code]
        rows = [(m, round(wave(i, *base), 2)) for i, m in enumerate(months()) if a <= m <= b]
        if code == 24369:
            rows = [(m, UNEMP[m]) for m in months() if a <= m <= b and m in UNEMP]
    return [{"data": d.strftime("%d/%m/%Y"), "valor": str(v)} for d, v in rows]


UNEMP = {m: round(wave(i, 9, 3), 1) for i, m in enumerate(months(2012))}


def fake_get(url, accept="application/json", retries=3, timeout=60):
    if "api.bcb.gov.br" in url:
        code = int(re.search(r"sgs\.(\d+)", url).group(1))
        q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
        a = dt.datetime.strptime(q["dataInicial"][0], "%d/%m/%Y").date()
        b = dt.datetime.strptime(q["dataFinal"][0], "%d/%m/%Y").date()
        rows = sgs_payload(code, a, b)
        return json.dumps(rows) if rows else None
    if "apisidra" in url:
        t = int(re.search(r"/t/(\d+)", url).group(1)); v = int(re.search(r"/v/(\d+)", url).group(1))
        if t == 6381:
            hdr = {"D3C": "Trimestre Móvel (Código)"}
            rows = [(f"{m.year}{m.month:02d}", UNEMP[m], "Taxa de desocupação, na semana de referência", "%") for m in sorted(UNEMP)]
        elif t == 1737:
            hdr = {"D3C": "Mês (Código)"}
            rows = [(f"{m.year}{m.month:02d}", val, "IPCA - Variação acumulada em 12 meses", "%") for m, val in sorted(ipca12().items())]
        elif t in (1846, 1621):
            hdr = {"D3C": "Trimestre (Código)"}
            name = "Valores a preços correntes" if v == 585 else "Série encadeada do índice de volume trimestral com ajuste sazonal"
            rows = [(f"{y}0{q}", round((300000 * 1.025 ** ((y - 2000) * 4 + q)) if v == 585 else 100 * 1.006 ** ((y - 2000) * 4 + q), 2), name, "x")
                    for y in range(2000, TODAY.year + 1) for q in range(1, 5) if dt.date(y, 3 * q, 1) < TODAY - dt.timedelta(days=120)]
        else:
            hdr = {"D3C": "Trimestre (Código)"}
            name = "Taxa trimestral (em relação ao mesmo período do ano anterior)" if v == 6561 else "Taxa trimestre contra trimestre imediatamente anterior"
            rows = [(f"{y}0{q}", round(wave(y * 4 + q, 2 if v == 6561 else 0.5, 2), 1), name, "%")
                    for y in range(2000, TODAY.year + 1) for q in range(1, 5) if dt.date(y, 3 * q, 1) < TODAY - dt.timedelta(days=120)]
        header = dict(D1C="Brasil (Código)", D2C="Variável (Código)", D2N="Variável", MN="Unidade de Medida", V="Valor", **hdr)
        return json.dumps([header] + [dict(D1C="1", D2N=n, D3C=c, MN=u, V=str(val)) for c, val, n, u in rows])
    if "api.stlouisfed.org" in url:
        code = re.search(r"series_id=([A-Z0-9]+)", url).group(1)
        rows = fake_get(f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={code}").splitlines()[1:]
        return json.dumps({"observations": [{"date": r.split(",")[0], "value": r.split(",")[1]} for r in rows]})
    if "fred.stlouisfed" in url:
        code = re.search(r"id=([A-Z0-9]+)", url).group(1)
        spec = {"CPIAUCSL": (170, 0.0022, "m"), "EXPINF1YR": (2.5, 0, "m"), "FEDFUNDS": (2.5, 0, "m"), "UNRATE": (5.5, 0, "m"),
                "GDPC1": (13000, 0.005, "q"), "GDP": (10000, 0.009, "q"), "DRALACBS": (2.5, 0, "q"), "SP500": (2000, 0.0003, "d")}[code]
        lines = [f"observation_date,{code}"]
        base, g, f = spec
        if f == "d":
            d = TODAY - dt.timedelta(days=3650); i = 0
            while d < TODAY:
                if d.weekday() < 5:
                    lines.append(f"{d},{base * (1 + g) ** i:.2f}"); i += 1
                d += dt.timedelta(days=1)
        else:
            for i, m in enumerate(months()):
                if f == "q" and m.month not in (1, 4, 7, 10):
                    continue
                val = base * (1 + g) ** i if g else wave(i, base, base / 3)
                lines.append(f"{m},{val:.3f}")
        return "\n".join(lines)
    if "olinda" in url:
        vals = [{"Indicador": "IPCA", "Data": str(TODAY - dt.timedelta(days=k)), "Mediana": round(wave(k, 4.5, 1), 4)} for k in range(9000, 0, -7)]
        return json.dumps({"value": vals})
    if "worldbank" in url:
        code = re.search(r"indicator/([A-Z.]+)", url).group(1); c = re.search(r"country/([A-Z]+)", url).group(1)
        base = {"CM.MKT.LCAP.GD.ZS": 40 if c == "BRA" else 150, "CM.MKT.LCAP.CD": 8e11, "PA.NUS.PPP": 2.0, "NY.GDP.MKTP.CD": 2e12 if c == "BRA" else 2.5e13}[code]
        rows = [{"indicator": {"value": code}, "date": str(y), "value": wave(y, base, base / 5)} for y in range(TODAY.year - 1, 1999, -1)]
        return json.dumps([{"lastupdated": "2026-11-11"}, rows])
    if "b3.com.br" in url:
        y = int(json.loads(base64.b64decode(url.rsplit("/", 1)[1]))["year"])
        res = []
        for day in range(1, 32):
            r = {"day": day}
            for m in range(1, 13):
                try:
                    d = dt.date(y, m, day)
                except ValueError:
                    r[f"rateValue{m}"] = None; continue
                ok = d.weekday() < 5 and d < TODAY
                v = 15000 * 1.07 ** ((d - dt.date(2000, 1, 1)).days / 365)
                r[f"rateValue{m}"] = f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".") if ok else None
            res.append(r)
        return json.dumps({"results": res})
    if "api.bls.gov" in url:
        data = [{"year": str(m.year), "period": f"M{m.month:02d}", "value": f"{170 * 1.0022 ** i:.3f}"} for i, m in enumerate(months())]
        return json.dumps({"status": "REQUEST_SUCCEEDED", "Results": {"series": [{"data": data[::-1][:36]}]}})
    raise AssertionError("unmocked URL " + url)


def main():
    tmp = tempfile.mkdtemp()
    for mod in (F, V, I):
        mod.DATA = tmp
    F.DATA_FILE = V.DATA_FILE = I.DATA_FILE = os.path.join(tmp, "data.json")
    I.OUT = os.path.join(tmp, "insights.json")
    S.http_get = fake_get
    os.environ["FRED_API_KEY"] = "offline-test"     # route FRED through the (mocked) API path
    ok, total = F.main()
    assert ok == total, f"only {ok}/{total} raw series parsed"
    summary = V.main()
    os.environ.pop("ANTHROPIC_API_KEY", None)
    I.main()
    doc = json.load(open(F.DATA_FILE))
    for p in doc["panels"]:
        for ch in p["charts"]:
            for sid, _, _ in ch["series"]:
                assert sid in doc["series"] and doc["series"][sid]["points"], f"panel {p['id']} missing {sid}"
    print("\nAll panel series present. Validation summary on synthetic data:", summary)
    out = os.path.join(HERE, "_offline_output")
    shutil.rmtree(out, ignore_errors=True); shutil.copytree(tmp, out)
    print("Synthetic output copied to", out)


if __name__ == "__main__":
    main()
