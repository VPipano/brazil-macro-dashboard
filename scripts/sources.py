"""Thin clients for each official data source. Python standard library only."""
import base64
import csv
import datetime as dt
import io
import json
import time
import urllib.error
import urllib.parse
import urllib.request

UA = "Mozilla/5.0 (compatible; brazil-macro-dashboard/1.0)"


class SourceError(Exception):
    pass


def http_get(url, accept="application/json", retries=3, timeout=60):
    last = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": accept})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read().decode("utf-8-sig")
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None                      # "no data in this window" for SGS
            last = f"HTTP {e.code}"
            if 400 <= e.code < 500 and e.code != 429:
                break
        except Exception as e:                   # timeouts, resets
            last = repr(e)
        time.sleep(3 * (attempt + 1))
    raise SourceError(f"GET failed ({last}): {url}")


def _num(s):
    return float(str(s).strip())


# --- Banco Central do Brasil: SGS ---------------------------------------------
def sgs(code, start_year, daily=False):
    """Returns ([(iso_date, value)], meta). Daily series are limited to 10-year windows."""
    today = dt.date.today()
    out = {}
    step = 8 if daily else 40
    y = start_year
    while y <= today.year:
        y2 = min(y + step, today.year)
        url = (f"https://api.bcb.gov.br/dados/serie/bcdata.sgs.{code}/dados?formato=json"
               f"&dataInicial=01/01/{y}&dataFinal=31/12/{y2}")
        txt = http_get(url)
        if txt:
            data = json.loads(txt)
            if isinstance(data, dict):
                raise SourceError(f"SGS {code}: {data.get('error') or data}")
            for row in data:
                if row.get("valor") in (None, ""):
                    continue
                d = dt.datetime.strptime(row["data"], "%d/%m/%Y").date()
                if d > today:
                    continue                       # e.g. Selic target is pre-filled until the next Copom
                out[d.isoformat()] = _num(row["valor"])
        y = y2 + 1
    if not out:
        raise SourceError(f"SGS {code}: no observations returned")
    return sorted(out.items()), {"api_url": f"https://api.bcb.gov.br/dados/serie/bcdata.sgs.{code}/dados?formato=json"}


# --- IBGE: SIDRA ----------------------------------------------------------------
def sidra(table, variable, extra="", expect_name=None, period="all"):
    url = f"https://apisidra.ibge.gov.br/values/t/{table}/n1/all/v/{variable}/p/{period}{extra}"
    rows = json.loads(http_get(url))
    header, rows = rows[0], rows[1:]
    pkey = next(k for k, v in header.items()
                if k.endswith("C") and any(w in v for w in ("Mês", "Trimestre")))
    periodic = header[pkey]
    out, names, units = [], set(), set()
    for r in rows:
        names.add(r.get("D2N", ""))
        units.add(r.get("MN", ""))
        v = r.get("V")
        try:
            val = _num(v)
        except (TypeError, ValueError):
            continue                               # '...', '-', 'X' = not available
        code = r[pkey]
        yr, n = int(code[:4]), int(code[4:])
        if "Trimestre" in periodic and "Móvel" not in periodic:
            month = 3 * (n - 1) + 1                # quarter -> first month of quarter (same as FRED)
        else:
            month = n                              # month, or end month of rolling quarter
        out.append((dt.date(yr, month, 1).isoformat(), val))
    meta = {"api_url": url, "source_variable_name": " | ".join(sorted(names)), "source_unit": " | ".join(sorted(units))}
    if expect_name and not any(expect_name.lower() in n.lower() for n in names):
        raise SourceError(f"SIDRA {table}/{variable}: variable name {names} does not contain '{expect_name}'")
    if not out:
        raise SourceError(f"SIDRA {table}/{variable}: no observations")
    return sorted(out), meta


# --- FRED (St. Louis Fed) -----------------------------------------------------------
# With a free FRED_API_KEY (env var / GitHub secret) we use the official API, which is
# reliable from cloud servers. Without it we fall back to the public CSV download, which
# works from home connections but often times out from GitHub's servers.
BROWSER_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"


def fred(code, start_year):
    import os
    key = os.environ.get("FRED_API_KEY", "").strip()
    if key:
        url = ("https://api.stlouisfed.org/fred/series/observations?"
               + urllib.parse.urlencode({"series_id": code, "api_key": key, "file_type": "json",
                                         "observation_start": f"{start_year}-01-01"}))
        data = json.loads(http_get(url, retries=3, timeout=60))
        out = [(o["date"], _num(o["value"])) for o in data.get("observations", []) if o["value"] not in (".", "")]
        if not out:
            raise SourceError(f"FRED API {code}: no observations")
        return out, {"api_url": url.replace(key, "<key>")}
    url = f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={code}&cosd={start_year}-01-01"
    req = urllib.request.Request(url, headers={"User-Agent": BROWSER_UA, "Accept": "text/csv,*/*"})
    try:
        with urllib.request.urlopen(req, timeout=25) as r:
            txt = r.read().decode("utf-8-sig")
    except Exception as e:
        raise SourceError(f"FRED CSV {code} unreachable ({e!r}); add a free FRED_API_KEY secret to fix")
    rdr = csv.reader(io.StringIO(txt))
    header = next(rdr)
    if len(header) < 2 or header[1].strip() != code:
        raise SourceError(f"FRED {code}: unexpected CSV header {header}")
    out = []
    for row in rdr:
        if len(row) < 2 or row[1].strip() in ("", ".", "NA"):
            continue
        out.append((row[0][:10], _num(row[1])))
    if not out:
        raise SourceError(f"FRED {code}: no observations")
    return out, {"api_url": url}


# --- BCB Focus survey (Olinda OData) ------------------------------------------------
def focus_ipca_12m():
    base = "https://olinda.bcb.gov.br/olinda/servico/Expectativas/versao/v1/odata/ExpectativasMercadoInflacao12Meses"
    q = {"$filter": "Indicador eq 'IPCA' and Suavizada eq 'S' and baseCalculo eq 0",
         "$select": "Indicador,Data,Mediana", "$orderby": "Data asc", "$top": "100000", "$format": "json"}
    url = base + "?" + urllib.parse.urlencode(q, quote_via=urllib.parse.quote)
    data = json.loads(http_get(url))["value"]
    out = [(r["Data"][:10], float(r["Mediana"])) for r in data if r.get("Indicador") == "IPCA" and r.get("Mediana") is not None]
    if not out:
        raise SourceError("Focus: no observations")
    return out, {"api_url": url}


# --- World Bank -------------------------------------------------------------------------
def worldbank(country, code, start_year, month=7, scale=1.0):
    url = (f"https://api.worldbank.org/v2/country/{country}/indicator/{code}"
           f"?format=json&per_page=500&date={start_year}:{dt.date.today().year}")
    data = json.loads(http_get(url))
    if not isinstance(data, list) or len(data) < 2 or data[1] is None:
        raise SourceError(f"World Bank {country}/{code}: {data}")
    name = data[1][0]["indicator"]["value"] if data[1] else ""
    out = [(f"{int(r['date'])}-{month:02d}-01", r["value"] * scale) for r in data[1] if r.get("value") is not None]
    if not out:
        raise SourceError(f"World Bank {country}/{code}: no observations")
    return sorted(out), {"api_url": url, "source_variable_name": name, "last_updated": data[0].get("lastupdated")}


# --- B3: Ibovespa daily closes ---------------------------------------------------------------
def b3_ibovespa(years):
    out = {}
    for y in years:
        param = base64.b64encode(json.dumps({"index": "IBOVESPA", "language": "pt-br", "year": str(y)},
                                            separators=(",", ":")).encode()).decode()
        url = f"https://sistemaswebb3-listados.b3.com.br/indexStatisticsProxy/IndexCall/GetPortfolioDay/{param}"
        txt = http_get(url)
        if not txt:
            continue
        for r in json.loads(txt).get("results", []):
            for m in range(1, 13):
                v = r.get(f"rateValue{m}")
                if not v:
                    continue
                try:
                    d = dt.date(y, m, int(r["day"]))
                except ValueError:
                    continue
                out[d.isoformat()] = float(v.replace(".", "").replace(",", "."))
        time.sleep(0.5)
    if not out:
        raise SourceError("B3: no observations")
    return sorted(out.items()), {"api_url": "https://sistemaswebb3-listados.b3.com.br/indexStatisticsProxy/IndexCall/GetPortfolioDay/<base64 year>"}


# --- BLS public API v1 (no key; used only for cross-checks) -------------------------
def bls_latest(code):
    url = f"https://api.bls.gov/publicAPI/v1/timeseries/data/{code}"
    data = json.loads(http_get(url))
    if data.get("status") != "REQUEST_SUCCEEDED":
        raise SourceError(f"BLS {code}: {data.get('message')}")
    out = []
    for r in data["Results"]["series"][0]["data"]:
        if r["period"].startswith("M") and r["period"] != "M13" and r["value"] not in ("-", ""):
            out.append((f"{r['year']}-{r['period'][1:]}-01", _num(r["value"])))
    return sorted(out), {"api_url": url}
