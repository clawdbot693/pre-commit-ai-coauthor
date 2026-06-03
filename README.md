# pre-commit-ai-coauthor

A [pre-commit](https://pre-commit.com/) hook that detects `Co-Authored-By:`
trailers in commit messages matching a configurable allowlist of AI markers
(by default: `claude.com`, `anthropic.com`, `openai.com`, `copilot`, `bot`).

It can **warn**, **block**, or **strip** those trailers, depending on how you
configure it.

## What it does

When you commit, the hook scans the commit message for `Co-Authored-By:`
trailers. Only trailers are inspected — the `Author:` line and ordinary body
text are never touched. Matching is **case-insensitive** and uses **word
boundaries**, so a real human like `Robert Abbott` is never mistaken for the
`bot` marker, while a genuine `dependabot[bot]` account still matches.

| Mode    | Behaviour                                                              |
| ------- | ---------------------------------------------------------------------- |
| `warn`  | Prints a warning to stderr and **exits 0** — the commit proceeds. (default) |
| `block` | Prints to stderr and **exits non-zero** — the commit is aborted.       |
| `strip` | Rewrites the commit message, removing matched trailers, then exits 0.  |

Non-matching trailers (such as a human co-author) are always left intact,
including in `strip` mode.

## Installation

1. Install `pre-commit` if you haven't already:

```bash
   pip install pre-commit
```

2. Add this hook to your repository's `.pre-commit-config.yaml` (see the
   snippet below).

3. Because this hook runs on the `commit-msg` stage, install that hook type:

```bash
   pre-commit install --hook-type commit-msg
```

## `.pre-commit-config.yaml` snippet

```yaml
repos:
  - repo: https://github.com/clawdbot693/pre-commit-ai-coauthor
    rev: v0.1.0
    hooks:
      - id: detect-ai-coauthors
        # Mode is per-repo. Choose one of: warn (default) | block | strip
        args: [--mode, warn]
```

### Choosing a mode

```yaml
      # Abort the commit if an AI co-author trailer is present:
      - id: detect-ai-coauthors
        args: [--mode, block]
```

```yaml
      # Silently rewrite the message to drop AI co-author trailers:
      - id: detect-ai-coauthors
        args: [--mode, strip]
```

### Customising the allowlist

Pass a comma-separated `--allowlist`. This **replaces** the default list, so
include any defaults you still want:

```yaml
      - id: detect-ai-coauthors
        args:
          - --mode
          - block
          - --allowlist
          - claude.com,anthropic.com,openai.com,copilot,bot,gemini,duet
```

## Running manually

```bash
# Run against the current commit message during a commit:
pre-commit run detect-ai-coauthors --hook-stage commit-msg

# Or invoke the script directly on a message file:
python detect_ai_authors.py --mode block path/to/COMMIT_EDITMSG
```

## Development

```bash
pip install -e ".[dev]"
pytest
```

The test suite (`tests/test_detect_ai_authors.py`) covers all three modes,
the "Anthony Real Human" false-positive guard, word-boundary matching, the
match scope, and the configurable allowlist.

## License

MIT

<!-- KAN-52 live API smoke test: throwaway draft PR, will be closed. -->
