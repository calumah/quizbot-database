# Contributing

Thanks for helping! There are two kinds of contributions, each with its own pull request template.

| You want to... | Open a PR with |
|---|---|
| **Add questions** (new or existing theme/language) | [`?template=new_questions.md`](../../compare?expand=1&template=new_questions.md) |
| **Fix existing questions** (wrong answer, typo, difficulty, image...) | [`?template=correction.md`](../../compare?expand=1&template=correction.md) |

Not comfortable with Git? Open an issue instead ([wrong question](../../issues/new?template=wrong_question.yml) or
[propose questions](../../issues/new?template=propose_questions.yml)).

## Steps

1. Fork the repository and create a branch.
2. Add or edit files under `quizzes/<lang>/<theme>/` (see the [README](README.md) for the format and
   writing guidelines). For a new file, a random name (`openssl rand -hex 4`) avoids conflicts.
3. Run `uv run scripts/validate.py --strict`: this is what the CI runs.
4. Open a pull request using the right template.

## What happens next

The CI checks the format. A maintainer then reviews what it can't check: the facts, originality (no copying
from other quizzes) and image licenses. Pull requests are squash-merged.

By contributing, you agree that your questions are published under [CC BY 4.0](LICENSE).
