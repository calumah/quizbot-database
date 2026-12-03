#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml>=6"]
# ///
"""Generate the statistics page of this database (the equivalent of QuizBot's `/quiz list`).

Usage:
    uv run scripts/stats.py                 # writes _site/index.html and _site/stats.json
    uv run scripts/stats.py --out some/dir

Counts questions per language and theme, the difficulty split and how many questions a human has verified.
The files are validated first with the rules of `validate.py` (the script stops if any is invalid), and
`difficulty` / `origin` / `verified` are resolved like QuizBot and the validator do: a question's own value,
else its file's default. Questions without a difficulty are counted as "undetermined".

The GitHub Actions workflow `pages.yml` runs it on every push to `main` and publishes the result on GitHub Pages.
"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from html import escape
from pathlib import Path

import yaml
from validate import DIFFICULTIES, ROOT, Report, check_file, collect

DIFFS = (*DIFFICULTIES, "unset")
DIFF_LABELS = {"easy": "Easy", "medium": "Medium", "hard": "Hard", "unset": "Undetermined"}
REPO_URL = "https://github.com/calumah/quizbot-database"


def new_counter() -> dict:
    return {"questions": 0, "verified": 0, "difficulty": dict.fromkeys(DIFFS, 0)}


def add(counter: dict, difficulty: str, verified: bool) -> None:
    counter["questions"] += 1
    counter["verified"] += verified
    counter["difficulty"][difficulty] += 1


def compute() -> dict:
    """Validates every file, then returns the statistics."""
    report = Report()
    languages: dict[str, dict] = {}  # lang -> {"themes": {theme: {"title", **counter}}, **counter}
    total = new_counter()
    for path in collect([]):
        rel = path.relative_to(ROOT).as_posix()
        result = check_file(path, rel, report)
        if result is None:
            continue
        theme, lang, _ = result
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        lang_entry = languages.setdefault(lang, {**new_counter(), "themes": {}})
        theme_entry = lang_entry["themes"].setdefault(theme, {**new_counter(), "title": None})
        if theme_entry["title"] is None and isinstance(data.get("title"), str):
            theme_entry["title"] = data["title"].strip()
        for q in data["questions"]:
            difficulty = q.get("difficulty", data.get("difficulty")) or "unset"
            verified = bool(q.get("verified", data.get("verified", False)))
            for counter in (total, lang_entry, theme_entry):
                add(counter, difficulty, verified)
    if report.errors:
        print("\n".join(f"error: {e}" for e in report.errors), file=sys.stderr)
        sys.exit("Invalid quiz files: fix them first (uv run scripts/validate.py)")

    for lang_entry in languages.values():
        for theme, entry in lang_entry["themes"].items():
            entry["title"] = entry["title"] or theme
        lang_entry["themes"] = dict(sorted(lang_entry["themes"].items()))
    themes = {t for lang_entry in languages.values() for t in lang_entry["themes"]}
    return {
        "generated": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "total": {**total, "languages": len(languages), "themes": len(themes)},
        "languages": dict(sorted(languages.items())),
    }


def pct(n: int, total: int) -> str:
    return f"{100 * n / total:.0f}%" if total else "0%"


def difficulty_bar(counts: dict[str, int]) -> str:
    total = sum(counts.values())
    segments = "".join(
        f'<span class="seg {d}" style="width:{100 * counts[d] / total:.2f}%" '
        f'title="{DIFF_LABELS[d]}: {counts[d]}"></span>'
        for d in DIFFS
        if counts[d]
    )
    return f'<div class="bar" role="img" aria-label="Difficulty split">{segments}</div>'


def legend(counts: dict[str, int]) -> str:
    total = sum(counts.values())
    items = "".join(
        f'<li><span class="dot {d}"></span>{DIFF_LABELS[d]} <b>{counts[d]}</b> '
        f'<small>{pct(counts[d], total)}</small></li>'
        for d in DIFFS
    )
    return f'<ul class="legend">{items}</ul>'


def hbars(rows: list[tuple[str, dict]]) -> str:
    """Horizontal bar chart, one row per (label, counter): bar length = questions, split by difficulty."""
    biggest = max((c["questions"] for _, c in rows), default=0) or 1
    out = []
    for label, c in rows:
        segments = "".join(
            f'<span class="seg {d}" style="width:{100 * c["difficulty"][d] / c["questions"]:.2f}%" '
            f'title="{DIFF_LABELS[d]}: {c["difficulty"][d]}"></span>'
            for d in DIFFS
            if c["difficulty"][d]
        )
        out.append(
            f'<div class="row"><span class="lbl">{label}</span>'
            f'<div class="track"><div class="fill" style="width:{100 * c["questions"] / biggest:.2f}%">{segments}</div></div>'
            f'<b class="val">{c["questions"]}</b></div>'
        )
    return f'<div class="hbars">{"".join(out)}</div>'


def language_name(code: str) -> str:
    return {"en": "English", "fr": "French"}.get(code, code.upper())


def render(stats: dict) -> str:
    total = stats["total"]
    languages = stats["languages"]
    cards = "".join(
        f'<div class="card"><b>{value}</b><span>{label}</span></div>'
        for value, label in (
            (total["questions"], "questions"),
            (total["languages"], "languages"),
            (total["themes"], "themes"),
            (total["verified"], f'verified by humans ({pct(total["verified"], total["questions"])})'),
        )
    )
    by_language = hbars([(f"{language_name(lang)} <small>{lang}</small>", e) for lang, e in languages.items()])
    by_theme = "".join(
        f"<h3>{language_name(lang)} <small>{lang}</small></h3>"
        + hbars(
            [
                (escape(t["title"]), t)
                for t in sorted(entry["themes"].values(), key=lambda t: (-t["questions"], t["title"]))
            ]
        )
        for lang, entry in languages.items()
    )
    tables = []
    head = "".join(f'<th class="n">{DIFF_LABELS[d]}</th>' for d in DIFFS)
    for lang, entry in languages.items():
        rows = "".join(
            f'<tr><td>{escape(t["title"])}<small> {escape(theme)}</small></td>'
            f'<td class="n">{t["questions"]}</td>'
            + "".join(f'<td class="n">{t["difficulty"][d] or "–"}</td>' for d in DIFFS)
            + f'<td class="n">{t["verified"] or "–"}</td></tr>'
            for theme, t in entry["themes"].items()
        )
        foot = (
            f'<tr><th>Total</th><th class="n">{entry["questions"]}</th>'
            + "".join(f'<th class="n">{entry["difficulty"][d] or "–"}</th>' for d in DIFFS)
            + f'<th class="n">{entry["verified"] or "–"}</th></tr>'
        )
        tables.append(
            f'<h3>{language_name(lang)} <small>{lang}</small></h3>'
            f'<div class="scroll"><table><thead><tr><th>Theme</th><th class="n">Questions</th>{head}'
            f'<th class="n">Verified by humans</th></tr></thead><tbody>{rows}</tbody><tfoot>{foot}</tfoot></table></div>'
        )
    verified = "".join(
        f'<div class="row"><span class="lbl">{language_name(lang)} <small>{lang}</small></span>'
        f'<div class="track"><div class="fill" style="width:{100 * e["verified"] / max(e["questions"], 1):.2f}%">'
        f'<span class="seg verified"></span></div></div>'
        f'<b class="val">{pct(e["verified"], e["questions"])}</b></div>'
        for lang, e in languages.items()
    )
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>QuizBot database statistics</title>
<style>
:root {{
  --bg: #fff; --fg: #1f2328; --muted: #656d76; --line: #d0d7de; --card: #f6f8fa; --link: #0969da;
  --easy: #2da44e; --medium: #d29922; --hard: #cf222e; --unset: #8c959f; --verified: #0969da;
}}
@media (prefers-color-scheme: dark) {{
  :root {{
    --bg: #0d1117; --fg: #e6edf3; --muted: #8d96a0; --line: #30363d; --card: #161b22; --link: #4493f8;
    --easy: #3fb950; --medium: #d29922; --hard: #f85149; --unset: #6e7681; --verified: #4493f8;
  }}
}}
* {{ box-sizing: border-box; }}
body {{ margin: 0; background: var(--bg); color: var(--fg);
  font: 16px/1.5 -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif; }}
main {{ max-width: 960px; margin: 0 auto; padding: 32px 16px 48px; }}
a {{ color: var(--link); }}
h1 {{ margin: 0 0 4px; }} h2 {{ margin: 40px 0 8px; }} h3 {{ margin: 20px 0 6px; font-size: 16px; }}
h2 small, h3 small, td small, .lbl small {{ color: var(--muted); font-weight: 400; }}
.lead {{ color: var(--muted); margin: 0 0 24px; }}
.cards {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 12px; }}
.card {{ background: var(--card); border: 1px solid var(--line); border-radius: 8px; padding: 12px 16px; }}
.card b {{ display: block; font-size: 28px; line-height: 1.2; }} .card span {{ color: var(--muted); }}
.bar {{ display: flex; height: 16px; border-radius: 8px; overflow: hidden; background: var(--line); margin-top: 12px; }}
.seg {{ display: block; height: 100%; }}
.seg.easy, .dot.easy {{ background: var(--easy); }} .seg.medium, .dot.medium {{ background: var(--medium); }}
.seg.hard, .dot.hard {{ background: var(--hard); }} .seg.unset, .dot.unset {{ background: var(--unset); }}
.seg.verified {{ background: var(--verified); width: 100%; }}
.legend {{ list-style: none; display: flex; flex-wrap: wrap; gap: 4px 20px; padding: 0; margin: 8px 0 0; }}
.dot {{ display: inline-block; width: 10px; height: 10px; border-radius: 50%; margin-right: 6px; }}
.legend small {{ color: var(--muted); }}
.row {{ display: grid; grid-template-columns: minmax(90px, 160px) 1fr 3.5em; align-items: center; gap: 10px; padding: 3px 0; }}
.lbl {{ overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }}
.track {{ height: 14px; }}
.fill {{ display: flex; height: 100%; border-radius: 7px; overflow: hidden; }}
.val {{ text-align: right; font-variant-numeric: tabular-nums; }}
.scroll {{ overflow-x: auto; }}
table {{ width: 100%; border-collapse: collapse; }}
th, td {{ padding: 6px 10px; border-bottom: 1px solid var(--line); text-align: left; white-space: nowrap; }}
th.n, td.n {{ text-align: right; font-variant-numeric: tabular-nums; }}
thead th {{ color: var(--muted); font-weight: 600; }} tfoot th {{ border-top: 2px solid var(--line); border-bottom: 0; }}
.muted-section {{ color: var(--muted); }} .muted-section h2 {{ color: var(--fg); font-size: 18px; }}
footer {{ margin-top: 40px; color: var(--muted); font-size: 14px; }}
</style>
</head>
<body>
<main>
<h1>QuizBot database</h1>
<p class="lead">Questions in the open <a href="{REPO_URL}">quizbot-database</a>, updated on every change to <code>main</code>.</p>
<div class="cards">{cards}</div>
<h2>Difficulty</h2>
{difficulty_bar(total["difficulty"])}
{legend(total["difficulty"])}
<h2>Questions by language</h2>
{by_language}
<h2>Questions by theme</h2>
{by_theme}
<h2>Details</h2>
{"".join(tables)}
<div class="muted-section">
<h2>Verified by humans</h2>
{verified}
<p>{total["verified"]} of {total["questions"]} questions checked by a person.
<a href="{REPO_URL}#provenance">Help verify some</a>.</p>
</div>
<footer>Generated {stats["generated"]} · <a href="stats.json">stats.json</a> ·
<a href="{REPO_URL}/blob/main/CONTRIBUTING.md">Contribute</a> · Questions under
<a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a></footer>
</main>
</body>
</html>
"""


def main(argv: list[str]) -> int:
    out = ROOT / "_site"
    if "--out" in argv:
        out = Path(argv[argv.index("--out") + 1])
    stats = compute()
    out.mkdir(parents=True, exist_ok=True)
    (out / "index.html").write_text(render(stats), encoding="utf-8")
    (out / "stats.json").write_text(json.dumps(stats, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    total = stats["total"]
    print(
        f"{total['questions']} questions, {total['languages']} languages, {total['themes']} themes "
        f"-> {out / 'index.html'}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
