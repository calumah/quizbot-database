# QuizBot database

An open, multilingual database of multiple-choice quiz questions, in plain YAML.
It is the question set of [QuizBot](https://github.com/calumah/slack-quizbot), a live quiz bot for Slack,
but the format is simple enough to be used by any quiz tool.

[![questions](https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fcalumah.github.io%2Fquizbot-database%2Fstats.json&query=%24.total.questions&label=questions&color=blue)](https://calumah.github.io/quizbot-database/) [![themes](https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fcalumah.github.io%2Fquizbot-database%2Fstats.json&query=%24.total.themes&label=themes&color=blue)](https://calumah.github.io/quizbot-database/) [![languages](https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fcalumah.github.io%2Fquizbot-database%2Fstats.json&query=%24.total.languages&label=languages&color=blue)](https://calumah.github.io/quizbot-database/) [![verified by humans](https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fcalumah.github.io%2Fquizbot-database%2Fstats.json&query=%24.total.verified&label=verified%20by%20humans&color=green)](https://calumah.github.io/quizbot-database/)

Live counters per language, theme and difficulty: **<https://calumah.github.io/quizbot-database/>**
(updated on every change to `main`).

Questions are licensed under [CC BY 4.0](#license): you can reuse, adapt and redistribute them, including
commercially, as long as you credit the source.

## Layout

```
quizzes/<lang>/<theme>/<name>.yaml
```

Quiz files live under `quizzes/` (the rest of the repository is docs and tooling). **Only the content of a file
matters**: every YAML file under `quizzes/` is merged with the others by its `lang` and `theme` fields. Folders and
file names are a convention to keep things easy to browse: one folder per language, one per theme inside, then as
many files (and sub-folders) as you like, e.g. `quizzes/fr/movies/3f9c2a1b.yaml`,
`quizzes/fr/movies/classics/b07e44d0.yaml`. Any file name works; a random one (`openssl rand -hex 4`) simply avoids two
contributors editing the same file at the same time.

- `lang` is a lowercase [ISO 639-1](https://en.wikipedia.org/wiki/List_of_ISO_639_language_codes) code.
- `theme` is a stable id shared by every language (`movies`, `video-games`), lowercase letters, digits and dashes.
- If several files of a theme set a `title` in the same language, keep it the same (the validator warns otherwise).
- Each language is **written independently**: a theme doesn't need the same questions, or the same number of
  questions, in every language. Write questions that make sense for their audience rather than translating
  another language word for word.

Run `uv run scripts/validate.py` to see the current themes and question counts.

## File format

```yaml
theme: geography                 # required: theme id, same in every language
lang: en                         # required: language of this file
title: Geography                 # optional: theme name shown to players, in this language
time_per_question: 20            # optional: seconds to answer (>= 5), 20 by default
difficulty: medium               # optional: default difficulty of the file's questions
origin: human                    # optional: who wrote the questions, ai or human
verified: false                  # optional: true once a human has checked the facts
questions:
  - question: What is the capital of Australia?
    choices: [Sydney, Canberra, Melbourne, Perth]
    answer: 1                    # index of the right choice, counted from 0

  - question: Which of these countries are landlocked?
    choices: [Bolivia, Peru, Paraguay, Chile]
    answer: [0, 2]               # several right answers: a list of indices
    difficulty: hard
    time: 30
    explanation: Bolivia lost its coastline to Chile in the War of the Pacific (1879–1884).
    source: https://en.wikipedia.org/wiki/Landlocked_country

  - question: Which country does this flag belong to?
    choices: [Romania, Chad, Andorra, Moldova]
    answer: 1
    image: https://upload.wikimedia.org/wikipedia/commons/thumb/4/4b/Flag_of_Chad.svg/330px-Flag_of_Chad.svg.png
    image_alt: Vertical tricolor flag, blue, yellow and red
    explanation: Chad's flag is almost identical to Romania's; only the shade of blue differs.
```

### Question fields

| Field | Required | Description |
|---|---|---|
| `question` | yes | The question text. |
| `choices` | yes | 2 to 10 answers. Four is the usual; harder questions can offer more. |
| `answer` | yes | Index of the right choice (from 0), or a list of indices when several are right: players must then select all of them, and only them. Phrase such questions in the plural ("Which of these…are…?"). |
| `difficulty` | yes* | `easy`, `medium` or `hard`, on each question or as the file default. Shown to players. *Optional for QuizBot (the question shows as "undetermined"), but required by this repository's CI. |
| `time` | no | Seconds to answer (>= 5). Overrides `time_per_question`. |
| `explanation` | no | One or two sentences shown with the answer: the "did you know" part. |
| `source` | no | An http(s) link to learn more, ideally a Wikipedia article in the file's language. |
| `image` | no | Public http(s) URL of a png, jpg or gif image (see [Images](#images)). |
| `image_alt` | no | Short description of the image, for screen readers and as a fallback. |
| `origin` | no | `ai` or `human`: who wrote the question. Overrides the file's `origin`. See [Provenance](#provenance). |
| `verified` | no | `true` once a **human** has checked the question. Overrides the file's `verified`. |

## Provenance

`origin` and `verified` tell players and reusers how much to trust a question. They are optional and work like
`difficulty`: set them once at the top of a file, and override them on individual questions.

- `origin: ai` for questions generated by an AI (even if a human edited them a little), `origin: human` for
  questions a person wrote.
- `verified: true` only when a **person** has checked the right answer, the other choices and the explanation.
  A review by an AI doesn't count. Unset means `false`.

All the questions currently in the database were written by AI (`origin: ai`) and reviewed by AI, not yet by a
human. Help is welcome: pick a theme, list its unchecked questions, fix what's wrong and mark the rest as verified:

```bash
uv run scripts/validate.py --unverified quizzes/fr/movies/
```

To mark a whole file you've checked, add `verified: true` at the top. Otherwise add it to each question you've
checked. The validator prints the totals: `provenance: 1645 ai; 0 verified by a human`.

## Writing good questions

- **One unambiguous right answer** (or an explicit list of them). Avoid "Which is the best…", or facts that change
  often ("the current…") unless the question states a date.
- **Plausible wrong choices**: same kind of answer, similar length, no joke answer that gives the rest away.
- **Shuffle the right answer's position.** Don't always put it first.
- **Check the facts** and add a `source` when you can. An `explanation` makes the reveal much more fun.
- **Always set `difficulty`**, honestly: `easy` for most people, `medium` for curious players, `hard` for
  enthusiasts. Players see it on every question, and an unset one shows as "undetermined".
- **Write your own questions.** Don't copy them from other quiz sites, books or TV shows: their content is
  usually copyrighted, and share-alike sources (such as OpenQuizzDB, CC BY-SA) can't be relicensed under CC BY.

### YAML pitfalls

Quote a value when YAML could read it as something else. The validator catches these:

- `[Yes, No]`, `[On, Off]` become booleans: write `["Yes", "No"]`.
- `[1.10, 3.14]` become numbers and lose their formatting: write `["1.10", "3.14"]`. Integers like years are fine.
- Text containing `: ` or starting with `[`, `{`, `*`, `&`, `!`, `%`, `@` or a quote needs quotes.
- A choice ending with `?` inside `[...]` needs quotes.

## Images

- Only **public URLs**, no local files. The format must be png, jpg or gif (Slack can't display SVG or WebP).
- Prefer **[Wikimedia Commons](https://commons.wikimedia.org)**: its files are freely licensed and Wikimedia
  allows linking to them from other sites. Link to the file on `upload.wikimedia.org`, not the `File:` page.
- For an SVG (flags, maps, logos), use a PNG thumbnail at a common width (330, 500 or 960 px):
  `https://upload.wikimedia.org/wikipedia/commons/thumb/a/ab/Name.svg/330px-Name.svg.png`.
  The `a/ab` part comes from the file page: open the file on Commons and copy the image link.
- **Check the image license.** Public-domain images (most flags) need nothing. CC BY or CC BY-SA images need
  their author credited: add it to the `explanation`. Images are only linked, so they are not covered by this
  repository's license.
- The URL can give away the answer (`Flag_of_Chad.svg`): fine for casual play, worth knowing.

## Validation

```bash
uv run scripts/validate.py                    # everything under quizzes/
uv run scripts/validate.py quizzes/fr/movies/  # some files or folders
uv run scripts/validate.py --strict           # warnings fail too
uv run scripts/validate.py --unverified       # also list the questions no human has checked
```

[uv](https://docs.astral.sh/uv/) installs the script's only dependency (PyYAML) on the fly; with PyYAML already
installed, `python3 scripts/validate.py` works too. It exits with an error code if a file is invalid. On every push and pull request,
GitHub Actions runs it with `--strict`: warnings fail too, so every question must have a `difficulty`.

It checks everything QuizBot requires, plus: no unknown fields (catches
typos like `answers:`), no duplicate questions (across all the files of a theme) or choices, no values YAML turns into booleans or numbers, image
URLs pointing to a file rather than a page. Warnings (questions without `difficulty`, a file outside its `quizzes/<lang>/<theme>/` folder, different titles for a theme, an image outside Wikimedia, a missing
`image_alt`) don't fail the check, unless `--strict` is given.

## Statistics page

`uv run scripts/stats.py` builds the statistics page (`_site/index.html`) and its data (`_site/stats.json`):
questions per language and theme, difficulty split, verified-by-humans count. The `pages.yml` workflow runs it on every
push to `main` and publishes it on GitHub Pages (*Settings → Pages → Source: GitHub Actions*). The badges above read
`stats.json` through shields.io.

## Using it with QuizBot

Clone this repository inside the bot folder: `quizbot-database/` is gitignored there and its `quizzes/` folder
is part of the default `QUIZ_DIR`. Cloned elsewhere, point `QUIZ_DIR` at its `quizzes/` folder.

```bash
cd slack-quizbot
git clone https://github.com/calumah/quizbot-database.git
```

`QUIZ_DIR` takes several folders separated by `:`. The bot merges every file with the same theme and language, so you can add local questions on top of this database. Languages the bot doesn't support yet
are skipped. A `git pull` in the clone is enough to get new questions: the bot re-reads the files on every command.

## Contributing

1. Add questions to a new or existing file under `quizzes/<lang>/<theme>/` (create the folders for a new language
   or theme).
2. Run `uv run scripts/validate.py`.
3. Open a pull request: see [CONTRIBUTING.md](CONTRIBUTING.md) for the templates (adding questions vs.
   correcting existing ones).

By contributing, you agree that your questions are published under CC BY 4.0 and confirm that you wrote them
yourself (or that they come from a source compatible with CC BY 4.0, which you credit in the pull request).

## License

The questions in this repository are licensed under the
[Creative Commons Attribution 4.0 International license](https://creativecommons.org/licenses/by/4.0/)
(see [LICENSE](LICENSE)). When you reuse them, credit the source, for example:

> Questions from [QuizBot database](https://github.com/calumah/quizbot-database), CC BY 4.0.

Linked images keep their own licenses (see [Images](#images)).
