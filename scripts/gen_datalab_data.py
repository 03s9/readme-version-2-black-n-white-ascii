"""Fetch real GitHub data for the Data Lab page (needs `gh auth login`).

Run: python3 scripts/gen_datalab_data.py
Out: docs/datalab/data/{repos,languages,contributions}.json
shortcut: public data only, snapshot (not live); wire a cron Action when it should refresh itself.
"""
import json
import subprocess
from pathlib import Path

USER = "03s9"
OUT = Path(__file__).resolve().parent.parent / "docs/datalab/data"


def gh(*args):
    return json.loads(subprocess.run(["gh", "api", *args], check=True, capture_output=True, text=True).stdout)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    repos = gh(f"users/{USER}/repos?per_page=100")
    keep = ("name", "language", "stargazers_count", "forks_count", "size", "created_at", "pushed_at", "fork", "archived", "open_issues_count")
    (OUT / "repos.json").write_text(json.dumps([{k: r[k] for k in keep} for r in repos]))
    langs = [{"repo": r["name"], "language": lang, "bytes": b} for r in repos for lang, b in gh(f"repos/{USER}/{r['name']}/languages").items()]
    (OUT / "languages.json").write_text(json.dumps(langs))
    q = 'query{user(login:"%s"){contributionsCollection{contributionCalendar{weeks{contributionDays{date contributionCount weekday}}}}}}' % USER
    weeks = gh("graphql", "-f", f"query={q}")["data"]["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]
    days = [{"day": d["date"], "count": d["contributionCount"], "weekday": d["weekday"]} for w in weeks for d in w["contributionDays"]]
    (OUT / "contributions.json").write_text(json.dumps(days))
    print(len(repos), "repos", len(langs), "languages", len(days), "days")


if __name__ == "__main__":
    main()
