# Brazil macro monitor

A dashboard that tracks Brazil against a US benchmark, using only official sources. It refreshes itself on weekdays, checks its numbers against the sources, and can optionally have Claude write a short explanation and a news round-up for each indicator (currently switched off).

| Indicator | Brazil source | US benchmark source |
|---|---|---|
| Purchasing power parity | BCB PTAX (SGS 3698), IPCA (SGS 433), World Bank PPP factor | BLS CPI (FRED `CPIAUCSL`) |
| Real exchange rate | Own calculation + BCB SGS 11753 (vs USD) and 11752 (trade-weighted) | — |
| GDP and growth | IBGE SIDRA table 5932; IBC-Br (SGS 24363) shown separately as a proxy | BEA real GDP (FRED `GDPC1`) |
| Inflation | IPCA 12m (SGS 13522) + CMN target band | BLS CPI (FRED `CPIAUCSL`) |
| Interest rates | Selic target (SGS 432), Focus survey expectations | Fed funds (FRED `FEDFUNDS`), Cleveland Fed `EXPINF1YR` |
| Unemployment | IBGE PNAD Contínua (SIDRA 6381) | BLS U-3 (FRED `UNRATE`) |
| Taxa de inadimplência | BCB SGS 21082 / 21084 / 21083 | Fed delinquency rate (FRED `DRALACBS`) |
| Ibovespa and market cap | B3 Ibovespa daily; World Bank market cap | S&P 500 (FRED `SP500`); World Bank market cap |

US series come from FRED. Its public CSV download works from a home connection but often times out from GitHub's servers, so add a free **FRED API key** as the `FRED_API_KEY` secret (step 4b). Without the key, the US lines keep their last good values and are marked stale.

---

## Set it up on GitHub (about 15 minutes, no coding)

### 1. Create the repository
1. Go to https://github.com/new
2. Repository name: `brazil-macro-dashboard`. Choose **Public** (free GitHub Pages hosting needs a public repo). Leave every "Add a README / .gitignore / license" box unticked.
3. Click **Create repository**.

### 2. Upload the files
1. On the new repo's page, click the link **uploading an existing file**.
2. Unzip `brazil-macro-dashboard.zip` on your computer. Open the unzipped folder, select **everything inside it** (`.github`, `docs`, `scripts`, `tests`, `README.md`, `PROMPT.md`, `.gitignore`), and drag it onto the GitHub page.
3. Click **Commit changes**.
4. Check that a folder called `.github` appears in the repo's file list. If it does not (Windows sometimes skips folders whose name starts with a dot):
   - Click **Add file → Create new file**.
   - Type the name `.github/workflows/refresh.yml`. The slashes create the folders.
   - Paste the contents of `.github/workflows/refresh.yml` from the unzipped folder (open it in Notepad), then click **Commit changes**.

### 3. Allow the robot to save data and publish the page
1. **Settings → Actions → General.** Scroll to *Workflow permissions*, choose **Read and write permissions**, and click **Save**.
2. **Settings → Pages.** Under *Build and deployment → Source*, choose **GitHub Actions**.

### 4. Claude insight columns (currently switched off)
To turn them on later: set `INSIGHTS_ENABLED = True` in `scripts/config.py`, then:
1. Create an API key at https://platform.claude.com, under **API keys**. The API is billed separately from a Claude.ai subscription, so add a few dollars of credit.
2. In the repo, go to **Settings → Secrets and variables → Actions → New repository secret**.
   - Name: `ANTHROPIC_API_KEY`
   - Value: your key
3. Each refresh makes 8 Claude calls with up to 3 web searches each. That is roughly **$0.30–0.60 per refresh**, or about $7–13 a month on the weekday schedule. Without the key, the dashboard still works; the two columns say insights are not configured.

### 4b. Add a free FRED API key (recommended, 2 minutes)
1. Create a free account at https://fred.stlouisfed.org (Sign in → Create account).
2. Go to https://fredaccount.stlouisfed.org/apikeys and click **Request API Key**. Type a one-line description, such as "Class dashboard", and submit. Copy the 32-character key.
3. In the repo: **Settings → Secrets and variables → Actions → New repository secret**. Name: `FRED_API_KEY`. Value: the key.

### 5. Run the first refresh
1. Open the **Actions** tab. If GitHub asks, click **I understand my workflows, go ahead and enable them**.
2. Click **Refresh dashboard data** in the left menu, then **Run workflow → Run workflow**.
3. Wait 3–6 minutes for a green tick. The first run downloads all history since 2000. Later runs are faster.
4. Open the run. The **deploy** link in the summary is your dashboard: `https://<your-username>.github.io/brazil-macro-dashboard/`

From then on it runs by itself Monday–Friday at 14:23 Brasília time, after the central bank publishes the day's PTAX rate. To change the schedule, edit the `cron` line in `.github/workflows/refresh.yml`.

---

## How the refresh works

`scripts/refresh.py` runs four steps:

1. **Fetch** (`fetch_data.py`): downloads every series and builds the derived ones (growth rates, real rates, PPP, rebased indices). Everything goes into `docs/data/data.json`. If a source is down, the last good copy of that series is kept and flagged "stale" on the page.
2. **Validate** (`validate.py`): writes `docs/data/validation.json`. The results show at the top of the page under "Show validation details".
3. **Insights** (`insights.py`): Claude, with web search, writes the explanation and news columns into `docs/data/insights.json`. A news item is kept only if its link appeared in Claude's actual search results.
4. **Log**: adds a line to `docs/data/refresh_log.csv` with the time, how many sources worked, the validation results, and a link to the run.

The page shows **"Last successful refresh"** at the top, separately from each series' **latest observation date**, which is in the table under each chart.

## Validation: proving the numbers match the official sources

- **Layer 1, automatic.** Each series must have been fetched, sit in a plausible range, and be no older than its release calendar allows. Two published numbers are also recomputed from their inputs: IPCA 12-month from the monthly changes, and the PTAX monthly average from the daily rates.
- **Layer 2, automatic.** The latest value is pulled again through a second official route and compared:
  - unemployment from IBGE vs the BCB copy;
  - IPCA 12-month from the BCB vs IBGE;
  - US CPI from FRED vs the BLS.
- **Layer 3, manual (for your submission).** Download `docs/data/manual_check.csv`. It has one row per series, with our latest value and the official page to open. Fill in the value you see there, mark yes/no, and take a screenshot of each official page.

For **evidence of a successful refresh**, use any combination of:
- a screenshot of a green run in the Actions tab;
- the run's log (click into the "Fetch, validate, write insights" step);
- `docs/data/refresh_log.csv`;
- the "Data refresh …" commits in the repo history.

## Changing things
- Series, sources, panels, chart titles, Claude model: `scripts/config.py`
- Page layout and look: `docs/index.html`
- Test the pipeline without internet (fake data): `python tests/offline_test.py`
