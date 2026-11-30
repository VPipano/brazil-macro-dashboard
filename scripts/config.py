"""
Single place to configure the dashboard: what is fetched, from where, and how
each panel is drawn. The fetcher, validator, insight writer and the web page
all read from here (the page reads the copy written into docs/data/data.json).
"""

START_YEAR = 2000          # earliest year fetched (the page lets you zoom in)
FOCUS_COUNTRY = "Brazil"
BENCHMARK_COUNTRY = "United States"

# Claude "insight" columns (explanation + news). Off for now; set to True and add the
# ANTHROPIC_API_KEY secret to turn them back on.
INSIGHTS_ENABLED = False
CLAUDE_MODEL = "claude-sonnet-5-5"
CLAUDE_MAX_SEARCHES_PER_PANEL = 3

# ---------------------------------------------------------------------------
# Raw series pulled from primary sources.
# kind: sgs (Banco Central do Brasil), sidra (IBGE), fred (St. Louis Fed,
# public CSV, no key), focus (BCB Focus survey), wb (World Bank), b3 (B3).
# max_lag_days: if the latest observation is older than this, validation flags it.
# range: plausible bounds used by validation.
# ---------------------------------------------------------------------------
RAW = {
    # Exchange rate
    "ptax_d": dict(kind="sgs", code=1, daily=True, label="PTAX selling rate (daily)", unit="BRL per USD",
                   freq="Daily", source="Banco Central do Brasil, SGS series 1", max_lag_days=7, range=(0.5, 15)),
    "ptax_m": dict(kind="sgs", code=3698, label="PTAX selling rate, monthly average", unit="BRL per USD",
                   freq="Monthly", source="Banco Central do Brasil, SGS series 3698", max_lag_days=70, range=(0.5, 15)),
    "rer_bcb_usd": dict(kind="sgs", code=11753, label="Real exchange rate index vs USD (BCB, IPCA-deflated)",
                        unit="Index, Jun 1994=100", freq="Monthly", source="Banco Central do Brasil, SGS series 11753",
                        max_lag_days=200, range=(20, 300)),
    "reer_bcb": dict(kind="sgs", code=11752, label="Real effective exchange rate index (BCB, trade-weighted, IPCA)",
                     unit="Index, Jun 1994=100", freq="Monthly", source="Banco Central do Brasil, SGS series 11752",
                     max_lag_days=200, range=(20, 300)),
    # Prices
    "ipca_m": dict(kind="sgs", code=433, label="IPCA, monthly change", unit="% m/m", freq="Monthly",
                   source="IBGE via Banco Central do Brasil, SGS series 433", max_lag_days=70, range=(-3, 5)),
    "ipca_12m": dict(kind="sgs", code=13522, label="IPCA, 12-month change", unit="% y/y", freq="Monthly",
                     source="IBGE via Banco Central do Brasil, SGS series 13522", max_lag_days=70, range=(-5, 30)),
    "us_cpi": dict(kind="fred", code="CPIAUCSL", label="US CPI-U, all items, SA", unit="Index 1982-84=100",
                   freq="Monthly", source="US Bureau of Labor Statistics via FRED (CPIAUCSL)", max_lag_days=75,
                   range=(100, 500)),
    # Expected inflation
    "focus_ipca12m": dict(kind="focus", label="Focus survey: expected IPCA next 12 months (median, smoothed)",
                          unit="% ", freq="Daily (survey)", source="Banco Central do Brasil, Focus market survey (Olinda API)",
                          max_lag_days=10, range=(0, 20)),
    "us_expinf1y": dict(kind="fred", code="EXPINF1YR", label="US expected inflation, 1 year (Cleveland Fed model)",
                        unit="%", freq="Monthly", source="Federal Reserve Bank of Cleveland via FRED (EXPINF1YR)",
                        max_lag_days=75, range=(-2, 10)),
    # Rates
    "selic": dict(kind="sgs", code=432, daily=True, label="Selic target rate (Copom)", unit="% p.a.", freq="Daily",
                  source="Banco Central do Brasil, SGS series 432", max_lag_days=7, range=(1, 30)),
    "fedfunds": dict(kind="fred", code="FEDFUNDS", label="Effective federal funds rate", unit="% p.a.",
                     freq="Monthly", source="Federal Reserve Board via FRED (FEDFUNDS)", max_lag_days=70, range=(0, 12)),
    # Activity
    "gdp_br_yoy": dict(kind="sidra", table=5932, variable=6561, extra="/c11255/90707",
                       expect_name="mesmo período do ano anterior", label="Brazil real GDP, y/y",
                       unit="% y/y", freq="Quarterly", source="IBGE, Contas Nacionais Trimestrais (SIDRA table 5932)",
                       max_lag_days=250, range=(-15, 20)),
    "gdp_br_qoq": dict(kind="sidra", table=5932, variable=6564, extra="/c11255/90707",
                       expect_name="imediatamente anterior", label="Brazil real GDP, q/q seasonally adjusted",
                       unit="% q/q", freq="Quarterly", source="IBGE, Contas Nacionais Trimestrais (SIDRA table 5932)",
                       max_lag_days=250, range=(-15, 15)),
    "us_gdp": dict(kind="fred", code="GDPC1", label="US real GDP (chained 2017 USD, SAAR)", unit="Billions USD",
                   freq="Quarterly", source="US Bureau of Economic Analysis via FRED (GDPC1)", max_lag_days=250,
                   range=(10000, 60000)),
    "ibcbr": dict(kind="sgs", code=24363, label="IBC-Br activity index (not seasonally adjusted)", unit="Index (BCB base year)",
                  freq="Monthly", source="Banco Central do Brasil, SGS series 24363", max_lag_days=110, range=(50, 250)),
    # Labour
    "unemp_br": dict(kind="sidra", table=6381, variable=4099, expect_name="Taxa de desocupação",
                     label="Brazil unemployment rate (PNAD Contínua, rolling quarter)", unit="% of labour force",
                     freq="Monthly (3-month rolling)", source="IBGE, PNAD Contínua (SIDRA table 6381)",
                     max_lag_days=100, range=(3, 20)),
    "unemp_us": dict(kind="fred", code="UNRATE", label="US unemployment rate (U-3)", unit="% of labour force",
                     freq="Monthly", source="US Bureau of Labor Statistics via FRED (UNRATE)", max_lag_days=70,
                     range=(2, 16)),
    # Credit default
    "def_total": dict(kind="sgs", code=21082, label="Default rate, total loan book (90+ days)", unit="% of loan book",
                      freq="Monthly", source="Banco Central do Brasil, SGS series 21082", max_lag_days=100, range=(1, 10)),
    "def_pf": dict(kind="sgs", code=21084, label="Default rate, households (90+ days)", unit="% of loan book",
                   freq="Monthly", source="Banco Central do Brasil, SGS series 21084", max_lag_days=100, range=(1, 12)),
    "def_pj": dict(kind="sgs", code=21083, label="Default rate, firms (90+ days)", unit="% of loan book",
                   freq="Monthly", source="Banco Central do Brasil, SGS series 21083", max_lag_days=100, range=(0.5, 12)),
    "us_delinq": dict(kind="fred", code="DRALACBS", label="US delinquency rate, all loans, commercial banks (30+ days)",
                      unit="% of loans", freq="Quarterly", source="Federal Reserve Board via FRED (DRALACBS)",
                      max_lag_days=250, range=(0.5, 10)),
    # Equity market
    "ibov": dict(kind="b3", label="Ibovespa (closing points)", unit="Points", freq="Daily",
                 source="B3, Ibovespa daily evolution", max_lag_days=7, range=(5000, 500000)),
    "sp500": dict(kind="fred", code="SP500", label="S&P 500 (closing level)", unit="Points", freq="Daily",
                  source="S&P Dow Jones Indices via FRED (SP500)", max_lag_days=7, range=(500, 20000)),
    "mcap_gdp_br": dict(kind="wb", country="BRA", code="CM.MKT.LCAP.GD.ZS", month=12,
                        label="Brazil: market cap of listed domestic companies", unit="% of GDP", freq="Annual",
                        source="World Bank WDI (CM.MKT.LCAP.GD.ZS), from World Federation of Exchanges",
                        max_lag_days=900, range=(5, 300)),
    "mcap_gdp_us": dict(kind="wb", country="USA", code="CM.MKT.LCAP.GD.ZS", month=12,
                        label="US: market cap of listed domestic companies", unit="% of GDP", freq="Annual",
                        source="World Bank WDI (CM.MKT.LCAP.GD.ZS), from World Federation of Exchanges",
                        max_lag_days=900, range=(30, 400)),
    "mcap_usd_br": dict(kind="wb", country="BRA", code="CM.MKT.LCAP.CD", month=12, scale=1e-9,
                        label="Brazil: market cap of listed domestic companies", unit="USD billions", freq="Annual",
                        source="World Bank WDI (CM.MKT.LCAP.CD), from World Federation of Exchanges",
                        max_lag_days=900, range=(50, 5000)),
    # PPP
    "wb_ppp": dict(kind="wb", country="BRA", code="PA.NUS.PPP", month=7,
                   label="PPP conversion factor, GDP (World Bank ICP)", unit="BRL per international $",
                   freq="Annual", source="World Bank WDI (PA.NUS.PPP), International Comparison Program",
                   max_lag_days=1100, range=(0.5, 10)),
}

# Second, independent routes to the same numbers (validation layer 2).
CROSS_CHECKS = [
    dict(name="Unemployment: IBGE SIDRA vs BCB SGS 24369 mirror", series="unemp_br",
         alt=dict(kind="sgs", code=24369), tol=0.05),
    dict(name="IPCA 12m: BCB SGS 13522 vs IBGE SIDRA table 1737", series="ipca_12m",
         alt=dict(kind="sidra", table=1737, variable=2265, expect_name="12 meses"), tol=0.02),
    dict(name="US CPI: FRED vs BLS public API (CUSR0000SA0)", series="us_cpi",
         alt=dict(kind="bls", code="CUSR0000SA0"), tol=0.01),
]

# Official pages a human can open to check a number (validation layer 3).
HUMAN_URLS = {
    "sgs": "https://www3.bcb.gov.br/sgspub/consultarvalores/telaCvsSelecionarSeries.paint (search code {code})",
    "sidra": "https://sidra.ibge.gov.br/tabela/{table}",
    "fred": "https://fred.stlouisfed.org/series/{code}",
    "focus": "https://www.bcb.gov.br/publicacoes/focus",
    "wb": "https://data.worldbank.org/indicator/{code}?locations={country2}",
    "b3": "https://www.b3.com.br/pt_br/market-data-e-indices/indices/indices-amplos/indice-ibovespa-ibovespa-estatisticas-historicas.htm",
}

# ---------------------------------------------------------------------------
# Panels: one row each on the page. Series ids refer to derived series built in
# fetch_data.py (they include the raw ones above plus transformations).
# Colour slots: BR = green, US = blue, extra Brazil lines = orange / violet.
# ---------------------------------------------------------------------------
BR, US, C3, C4 = "br", "us", "c3", "c4"

PANELS = [
    dict(id="ppp", title="Purchasing power parity",
         question="Is the real cheap or expensive relative to what inflation differentials imply?",
         quote="BRL per USD (higher = weaker real).",
         transform=("Relative-PPP rate = PTAX × (IPCA index ÷ US CPI index), scaled so the average gap since 2000 is "
                    "zero. The World Bank PPP factor is an absolute-PPP benchmark (what 1 USD of spending buys in Brazil)."),
         charts=[
             dict(title="Market rate vs PPP benchmarks", unit="BRL per USD",
                  series=[("ptax_m", BR, "line"), ("ppp_implied", C3, "dash"), ("wb_ppp", C4, "step")]),
             dict(title="Misalignment vs relative PPP", unit="% (positive = real undervalued)",
                  series=[("ppp_gap", BR, "line")], zero=True),
         ]),
    dict(id="rer", title="Real exchange rate",
         question="Has Brazil become more or less competitive in real terms?",
         quote="Index, average since 2000 = 100. Higher = real weaker in real terms (more competitive).",
         transform=("Own bilateral RER = PTAX × US CPI ÷ IPCA index. BCB's series 11753 (vs USD) and 11752 "
                    "(trade-weighted) are rebased from Jun 1994=100 to the same 2000-to-date average."),
         charts=[dict(title="Real exchange rate indices", unit="Index (avg 2000–latest = 100)",
                      series=[("rer_own", BR, "line"), ("rer_bcb_usd_rb", C3, "dash"), ("reer_bcb_rb", C4, "line")])]),
    dict(id="gdp", title="GDP and growth",
         question="How fast is the Brazilian economy growing compared with the US?",
         quote="",
         transform=("Brazil growth rates are published by IBGE. US rates are computed from real GDP (GDPC1): "
                    "q/q is NOT annualized, to match IBGE. The IBC-Br is a separate monthly BCB activity index, "
                    "not GDP; its y/y is computed from the unadjusted index."),
         charts=[
             dict(title="Official GDP (IBGE / BEA): real growth, y/y", unit="% y/y",
                  series=[("gdp_br_yoy", BR, "line"), ("gdp_us_yoy", US, "line")], zero=True),
             dict(title="Official GDP: real growth, q/q seasonally adjusted (not annualized)", unit="% q/q",
                  series=[("gdp_br_qoq", BR, "bar"), ("gdp_us_qoq", US, "bar")], zero=True),
             dict(title="IBC-Br, BCB monthly activity index: a GDP PROXY, NOT GDP", unit="% y/y", proxy=True,
                  series=[("ibcbr_yoy", C3, "line")], zero=True),
         ]),
    dict(id="inflation", title="Inflation",
         question="Is inflation inside the central bank's target band, and how does it compare with the US?",
         quote="",
         transform=("IPCA 12-month change as published (SGS 13522). US CPI y/y computed from the CPI index. "
                    "Target band = CMN inflation target ± tolerance for each year."),
         charts=[dict(title="Consumer inflation, 12-month change", unit="% y/y",
                      series=[("ipca_12m", BR, "line"), ("us_cpi_yoy", US, "line"),
                              ("target_hi", "band", "band"), ("target_lo", "band", "band")], zero=True)]),
    dict(id="rates", title="Interest rates",
         question="How tight is monetary policy, in nominal and in real terms?",
         quote="",
         transform=("Policy rates at end of month. Real ex-ante = (1+i)/(1+expected inflation)−1, using the BCB "
                    "Focus 12-month IPCA median and the Cleveland Fed 1-year expectation. Real ex-post uses "
                    "realized 12-month inflation."),
         charts=[
             dict(title="Nominal policy rates", unit="% p.a.",
                  series=[("selic_m", BR, "line"), ("fedfunds", US, "line")]),
             dict(title="Real policy rates", unit="% p.a.",
                  series=[("real_exante_br", BR, "line"), ("real_expost_br", BR, "dash"),
                          ("real_exante_us", US, "line"), ("real_expost_us", US, "dash")], zero=True),
         ]),
    dict(id="unemployment", title="Unemployment rate",
         question="How slack is the labour market?",
         quote="",
         transform=("Brazil: PNAD Contínua rate for the 3 months ending in the month shown. US: monthly U-3. "
                    "Neither is transformed; definitions differ slightly (Brazil counts people aged 14+)."),
         charts=[dict(title="Unemployment rate", unit="% of labour force",
                      series=[("unemp_br", BR, "line"), ("unemp_us", US, "line")])]),
    dict(id="default", title="Taxa de inadimplência (credit default)",
         question="Are households and firms struggling to repay debt?",
         quote="",
         transform=("BCB: share of the financial system's loan book with an instalment 90+ days overdue. "
                    "US line counts loans 30+ days delinquent at commercial banks, quarterly. It is a looser "
                    "definition, so compare trends, not levels."),
         charts=[dict(title="Loans in default", unit="% of loan book",
                      series=[("def_total", BR, "line"), ("def_pf", C3, "line"), ("def_pj", C4, "line"),
                              ("us_delinq", US, "dash")])]),
    dict(id="equity", title="Stock market: Ibovespa and market capitalisation",
         question="How are Brazilian equities doing, in local currency and in dollars?",
         quote="",
         transform=("Ibovespa in USD = index points ÷ PTAX of the same day. Index lines are rebased to 100 at the "
                    "start of the selected period. Market cap is the World Bank's annual total for all listed "
                    "domestic companies, since no free official time series of the Ibovespa's own market cap exists."),
         charts=[
             dict(title="Equity indices, rebased to 100 at period start", unit="Index", rebase=True,
                  series=[("ibov", BR, "line"), ("ibov_usd", C3, "line"), ("sp500", US, "line")]),
             dict(title="Stock market capitalisation", unit="% of GDP", min_years=10,
                  series=[("mcap_gdp_br", BR, "bar"), ("mcap_gdp_us", US, "bar")]),
             dict(title="Brazil stock market capitalisation in dollars", unit="USD billions", min_years=10,
                  series=[("mcap_usd_br", BR, "bar")]),
         ]),
]

# Inflation targets set by the CMN: year -> (target, tolerance)
INFLATION_TARGETS = {
    2000: (6.0, 2.0), 2001: (4.0, 2.0), 2002: (3.5, 2.0), 2003: (4.0, 2.5), 2004: (5.5, 2.5),
    2005: (4.5, 2.5), **{y: (4.5, 2.0) for y in range(2006, 2017)}, 2017: (4.5, 1.5), 2018: (4.5, 1.5),
    2019: (4.25, 1.5), 2020: (4.0, 1.5), 2021: (3.75, 1.5), 2022: (3.5, 1.5), 2023: (3.25, 1.5),
}
TARGET_FROM_2024 = (3.0, 1.5)   # continuous target since 2025, same 3% ± 1.5 in 2024
