#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml>=6"]
# ///
"""Validate the quiz files of this database.

Usage:
    uv run scripts/validate.py            # every file under quizzes/
    uv run scripts/validate.py quizzes/fr/movies/ quizzes/en/
    uv run scripts/validate.py --strict   # warnings fail too
    uv run scripts/validate.py --unverified quizzes/fr/movies/   # list questions no human has checked
    python3 scripts/validate.py           # same, with PyYAML installed

Exits with status 1 if any file has an error. Warnings are printed but don't fail, unless `--strict`
is given. `difficulty` is expected on every question (or as the file default): it is shown to players,
and questions without it appear as "undetermined". `origin` (`ai` or `human`) and `verified` (a human
checked the facts) are optional provenance fields, per question or as file defaults.

The rules match what QuizBot (https://github.com/calumah/slack-quizbot) accepts, plus a few
checks for a shared database. Only the content of each file matters: every file under `quizzes/` is
merged by its `lang` and `theme` fields, and folders are a convention (`quizzes/<lang>/<theme>/…`,
any sub-folders and file names; a file stored elsewhere only gets a warning). Also checked: no unknown
fields (typos), no duplicate questions or choices within a theme (across files), no YAML values silently
turned into booleans or numbers.
"""

from __future__ import annotations

import re
import sys
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from urllib.parse import urlparse

import yaml

ROOT = Path(__file__).resolve().parent.parent
QUIZZES = ROOT / "quizzes"  # only this folder holds quiz files

THEME_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")
LANG_RE = re.compile(r"^[a-z]{2}$")  # ISO 639-1 code, lowercase
FILE_FIELDS = {"theme", "lang", "title", "time_per_question", "difficulty", "origin", "verified", "questions"}
QUESTION_FIELDS = {
    "question",
    "choices",
    "answer",
    "time",
    "explanation",
    "difficulty",
    "source",
    "image",
    "image_alt",
    "origin",
    "verified",
}
DIFFICULTIES = ("easy", "medium", "hard")
ORIGINS = ("ai", "human")  # who wrote the question
MIN_TIME = 5
MIN_CHOICES, MAX_CHOICES = 2, 10
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".gif"}  # what Slack can display
IMAGE_URL_MAX = 3000
SOURCE_URL_MAX = 2000
RECOMMENDED_IMAGE_HOST = "upload.wikimedia.org"


@dataclass
class Report:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    # Per (lang, theme), across files: question key -> where it was first seen, and title -> file.
    questions: dict[tuple[str, str], dict[str, str]] = field(default_factory=dict)
    titles: dict[tuple[str, str], dict[str, str]] = field(default_factory=dict)
    # Provenance: (origin or "unset", verified) -> number of questions; unverified questions for --unverified.
    provenance: dict[tuple[str, bool], int] = field(default_factory=dict)
    unverified: list[str] = field(default_factory=list)

    def error(self, msg: str) -> None:
        self.errors.append(msg)

    def warn(self, msg: str) -> None:
        self.warnings.append(msg)


def normalize(text: str) -> str:
    """Comparison key for duplicates: lowercase, no accents, no punctuation."""
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


def is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def check_url(value: object, loc: str, name: str, max_len: int, r: Report) -> str | None:
    if not isinstance(value, str) or not value.strip().startswith(("http://", "https://")):
        r.error(f"{loc}: '{name}' must be an http(s) URL")
        return None
    url = value.strip()
    if len(url) > max_len:
        r.error(f"{loc}: '{name}' URL too long ({max_len} characters max)")
    if url.startswith("http://"):
        r.warn(f"{loc}: '{name}' uses http://, prefer https://")
    return url


def check_image(value: object, loc: str, r: Report) -> None:
    url = check_url(value, loc, "image", IMAGE_URL_MAX, r)
    if url is None:
        return
    parsed = urlparse(url)
    suffix = PurePosixPath(parsed.path).suffix.lower()
    if suffix and suffix not in IMAGE_EXTS:
        hint = ""
        if suffix == ".svg":
            hint = " For Wikimedia Commons, use the PNG thumbnail (upload.wikimedia.org/…/330px-….svg.png)."
        r.error(f"{loc}: unsupported image format ({suffix}), use png, jpg or gif.{hint}")
    if parsed.hostname == "commons.wikimedia.org" or "/wiki/File:" in parsed.path:
        r.error(f"{loc}: 'image' points to a description page, use the file URL on {RECOMMENDED_IMAGE_HOST}")
    elif parsed.hostname != RECOMMENDED_IMAGE_HOST:
        r.warn(f"{loc}: image not hosted on {RECOMMENDED_IMAGE_HOST}: check it is stable and freely licensed")


def check_difficulty(value: object, loc: str, r: Report) -> None:
    if value is not None and value not in DIFFICULTIES:
        r.error(f"{loc}: 'difficulty' must be one of {', '.join(DIFFICULTIES)}")


def check_provenance(data: dict, loc: str, r: Report, default: tuple[str | None, bool] = (None, False)):
    """Checks `origin` / `verified` on a file or a question; returns the effective (origin, verified)."""
    origin, verified = default
    if "origin" in data:
        if data["origin"] in ORIGINS:
            origin = data["origin"]
        else:
            r.error(f"{loc}: 'origin' must be one of {', '.join(ORIGINS)}")
    if "verified" in data:
        if isinstance(data["verified"], bool):
            verified = data["verified"]
        else:
            r.error(f"{loc}: 'verified' must be true or false")
    return origin, verified


def check_question(raw: object, loc: str, r: Report) -> str | None:
    """Checks one question; returns its duplicate-detection key (text + image) if usable."""
    if not isinstance(raw, dict):
        r.error(f"{loc}: must be an object with at least 'question', 'choices' and 'answer'")
        return None
    for key in sorted(set(raw) - QUESTION_FIELDS):
        r.error(f"{loc}: unknown field '{key}' (allowed: {', '.join(sorted(QUESTION_FIELDS))})")

    text = raw.get("question")
    if not isinstance(text, str) or not text.strip():
        r.error(f"{loc}: missing or empty 'question'")
        text = None

    choices = raw.get("choices")
    n_choices = 0
    if not isinstance(choices, list) or not MIN_CHOICES <= len(choices) <= MAX_CHOICES:
        r.error(f"{loc}: 'choices' must be a list of {MIN_CHOICES} to {MAX_CHOICES} items")
    else:
        n_choices = len(choices)
        seen: dict[str, int] = {}
        for i, choice in enumerate(choices):
            if isinstance(choice, bool) or choice is None:
                # `[Yes, No]` or `[On, Off]` are booleans in YAML 1.1; `~` or an empty item is null.
                r.error(f"{loc}: choice {i} is read as {choice!r} by YAML, put it in quotes")
            elif isinstance(choice, float):
                r.error(f"{loc}: choice {i} is a number ({choice}), put it in quotes to keep it as written")
            elif not isinstance(choice, (str, int)):
                r.error(f"{loc}: choice {i} must be text")
            elif not str(choice).strip():
                r.error(f"{loc}: choice {i} is empty")
            else:
                key = normalize(str(choice)) or str(choice).strip()
                if key in seen:
                    r.error(f"{loc}: choices {seen[key]} and {i} are the same")
                seen.setdefault(key, i)

    answer = raw.get("answer")
    answers = answer if isinstance(answer, list) else [answer]
    if not answers or not all(is_int(a) for a in answers):
        r.error(f"{loc}: 'answer' must be a choice index (from 0) or a list of indices")
    else:
        if len(set(answers)) != len(answers):
            r.error(f"{loc}: 'answer' lists the same index twice")
        if n_choices:
            for a in answers:
                if not 0 <= a < n_choices:
                    r.error(f"{loc}: 'answer' {a} out of range (0 to {n_choices - 1})")
            if len(set(answers)) >= n_choices:
                r.error(f"{loc}: every choice is a right answer")

    if "time" in raw and (not is_int(raw["time"]) or raw["time"] < MIN_TIME):
        r.error(f"{loc}: 'time' must be an integer >= {MIN_TIME} (seconds)")
    check_difficulty(raw.get("difficulty"), loc, r)
    for key in ("explanation", "image_alt"):
        if key in raw and (not isinstance(raw[key], str) or not raw[key].strip()):
            r.error(f"{loc}: '{key}' must be non-empty text")
    if "source" in raw:
        check_url(raw["source"], loc, "source", SOURCE_URL_MAX, r)
    if "image" in raw:
        check_image(raw["image"], loc, r)
        if "image_alt" not in raw:
            r.warn(f"{loc}: image without 'image_alt' (text alternative)")
    if text is None:
        return None
    # Same wording with a different image ("Which flag is this?") is a different question.
    return normalize(text) + "|" + str(raw.get("image") or "").strip()


def check_file(path: Path, rel: str, r: Report) -> tuple[str, str, int] | None:
    """Checks one file; returns (theme, lang, number of questions) if its header is usable."""
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except UnicodeDecodeError:
        r.error(f"{rel}: not UTF-8")
        return None
    except yaml.YAMLError as e:
        r.error(f"{rel}: invalid YAML ({e})")
        return None
    if not isinstance(data, dict):
        r.error(f"{rel}: the file must contain a YAML object")
        return None
    for key in sorted(set(data) - FILE_FIELDS):
        r.error(f"{rel}: unknown top-level field '{key}' (allowed: {', '.join(sorted(FILE_FIELDS))})")

    theme, lang = data.get("theme"), data.get("lang")
    if not isinstance(theme, str) or not THEME_ID_RE.match(theme):
        r.error(f"{rel}: 'theme' is required: lowercase letters, digits and dashes (e.g. `video-games`)")
        theme = None
    if not isinstance(lang, str) or not LANG_RE.match(lang):
        r.error(f"{rel}: 'lang' is required: a lowercase ISO 639-1 code (e.g. `en`, `fr`, `es`)")
        lang = None
    if theme and lang:
        # Folders are only a convention (the content decides), but they help people find their way.
        if PurePosixPath(rel).parts[:3] != ("quizzes", lang, theme):
            r.warn(f"{rel}: by convention, theme '{theme}' in `{lang}` goes under quizzes/{lang}/{theme}/")
    if "title" in data and (not isinstance(data["title"], str) or not data["title"].strip()):
        r.error(f"{rel}: 'title' must be non-empty text")
    elif "title" in data and theme and lang:
        r.titles.setdefault((lang, theme), {}).setdefault(data["title"].strip(), rel)
    if "time_per_question" in data and (not is_int(data["time_per_question"]) or data["time_per_question"] < MIN_TIME):
        r.error(f"{rel}: 'time_per_question' must be an integer >= {MIN_TIME} (seconds)")
    check_difficulty(data.get("difficulty"), rel, r)
    file_provenance = check_provenance(data, rel, r)

    questions = data.get("questions")
    if not isinstance(questions, list) or not questions:
        r.error(f"{rel}: 'questions' must be a non-empty list")
        return None
    if data.get("difficulty") is None:
        missing = sum(1 for q in questions if isinstance(q, dict) and q.get("difficulty") is None)
        if missing:
            r.warn(
                f"{rel}: {missing}/{len(questions)} questions without 'difficulty' (shown as undetermined): "
                f"set it per question (easy, medium, hard) or as the file default"
            )
    seen = r.questions.setdefault((lang or "?", theme or rel), {})
    for i, raw in enumerate(questions):
        loc = f"{rel}, question {i + 1}"
        key = check_question(raw, loc, r)
        if isinstance(raw, dict):
            origin, verified = check_provenance(raw, loc, r, file_provenance)
            bucket = (origin or "unset", verified)
            r.provenance[bucket] = r.provenance.get(bucket, 0) + 1
            if not verified:
                r.unverified.append(f"{loc} [{origin or 'origin unset'}]: {str(raw.get('question', '')).strip()}")
        if key:
            if key in seen:
                r.error(f"{loc}: duplicate of {seen[key]}")
            seen.setdefault(key, loc)
    return (theme, lang, len(questions)) if theme and lang else None


def collect(args: list[str]) -> list[Path]:
    targets = [Path(a).resolve() for a in args] or [QUIZZES]
    files: set[Path] = set()
    for target in targets:
        if target.is_dir():
            files |= {
                p
                for p in target.rglob("*")
                if p.suffix in (".yaml", ".yml")
                and p.is_file()
                and not any(part.startswith(".") for part in p.relative_to(ROOT).parts)
            }
        elif target.is_file():
            files.add(target)
        else:
            sys.exit(f"Not found: {target}")
    return sorted(files)


def main(argv: list[str]) -> int:
    strict = "--strict" in argv
    list_unverified = "--unverified" in argv
    argv = [a for a in argv if a not in ("--strict", "--unverified")]
    report = Report()
    totals: dict[str, dict[str, int]] = {}  # lang -> theme -> questions
    files = collect(argv)
    for path in files:
        try:
            rel = path.relative_to(ROOT).as_posix()
        except ValueError:
            rel = str(path)
        if path.suffix == ".yml":
            report.error(f"{rel}: use the .yaml extension")
        result = check_file(path, rel, report)
        if result:
            theme, lang, n = result
            themes = totals.setdefault(lang, {})
            themes[theme] = themes.get(theme, 0) + n

    for (lang, theme), titles in sorted(report.titles.items()):
        if len(titles) > 1:
            variants = "; ".join(f"'{t}' in {f}" for t, f in titles.items())
            report.warn(f"{lang}/{theme}: files disagree on the theme title ({variants}), the bot uses the first one")
    if list_unverified:
        for line in report.unverified:
            print(f"unverified: {line}")
    for msg in report.warnings:
        print(f"warning: {msg}")
    for msg in report.errors:
        print(f"error: {msg}")
    for lang, themes in sorted(totals.items()):
        detail = ", ".join(f"{t} {n}" for t, n in sorted(themes.items()))
        print(f"{lang}: {sum(themes.values())} questions in {len(themes)} themes ({detail})")
    by_origin: dict[str, int] = {}
    for (origin, _), n in report.provenance.items():
        by_origin[origin] = by_origin.get(origin, 0) + n
    n_verified = sum(n for (_, verified), n in report.provenance.items() if verified)
    origins = ", ".join(f"{n} {o}" for o, n in sorted(by_origin.items()))
    print(f"provenance: {origins or 'no questions'}; {n_verified} verified by a human")
    status = f"{len(files)} files, {len(report.errors)} errors, {len(report.warnings)} warnings"
    failed = bool(report.errors or (strict and report.warnings))
    print(("FAILED: " if failed else "OK: ") + status)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
