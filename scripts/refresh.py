"""
Runs the whole refresh: fetch -> validate -> insights -> append to the refresh log.
This is what the GitHub Action calls on its schedule. Run it locally with:
    python scripts/refresh.py            (add --no-insights to skip Claude)
"""
import csv
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fetch_data       # noqa: E402
import validate         # noqa: E402
import insights         # noqa: E402

LOG = os.path.join(fetch_data.DATA, "refresh_log.csv")


def main():
    print("=== 1/3 Fetching data ===")
    ok, total = fetch_data.main()
    print("\n=== 2/3 Validating ===")
    summary = validate.main()
    n_ins = "skipped"
    if fetch_data.C.INSIGHTS_ENABLED and "--no-insights" not in sys.argv:
        print("\n=== 3/3 Writing insights with Claude ===")
        insights.main()
        with open(insights.OUT, encoding="utf-8") as f:
            ins = json.load(f)
        fresh = sum(1 for p in ins["panels"].values() if not p.get("stale") and not p.get("error"))
        n_ins = f"{fresh}/{len(ins['panels'])}"

    with open(fetch_data.DATA_FILE, encoding="utf-8") as f:
        doc = json.load(f)
    new = not os.path.exists(LOG)
    with open(LOG, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["run_at_utc", "result", "raw_series_ok", "raw_series_total", "validation_pass",
                        "validation_warn", "validation_fail", "insight_panels_fresh", "run_url"])
        run_url = ""
        if os.environ.get("GITHUB_RUN_ID"):
            run_url = (f"{os.environ.get('GITHUB_SERVER_URL')}/{os.environ.get('GITHUB_REPOSITORY')}"
                       f"/actions/runs/{os.environ['GITHUB_RUN_ID']}")
        result = "success" if ok == total else ("partial" if ok else "failed")
        w.writerow([doc["attempted_at"], result, ok, total, summary["pass"], summary["warn"], summary["fail"],
                    n_ins, run_url])
    print(f"\nRefresh finished: {result}. Log: {LOG}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
