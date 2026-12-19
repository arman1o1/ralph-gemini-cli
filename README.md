# 🔄 Ralph in Gemini CLI Extension

[![CI](https://github.com/arman1o1/ralph-gemini-cli/actions/workflows/ci.yml/badge.svg)](https://github.com/arman1o1/ralph-gemini-cli/actions/workflows/ci.yml)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/downloads/)
[![License: Apache-2.0](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](LICENSE)

> *"Iteration over perfection"*

**Ralph** is a zero-dependency Python package and Gemini CLI extension that enables **autonomous, self-improving development loops**. Task Gemini with a complex goal, track every iteration atomically in `.gemini/ralph-loop.local.md`, and stop only when a verified completion promise or iteration budget is reached.

![Ralph Loop Workflow](assets/flowchart.png)

## 📦 Installation

### Option 1: Install from GitHub (Recommended)

```bash
gemini extensions install https://github.com/arman1o1/ralph-gemini-cli
pip install git+https://github.com/arman1o1/ralph-gemini-cli.git
```

### Option 2: Install from Source

```bash
git clone https://github.com/arman1o1/ralph-gemini-cli.git
cd ralph-gemini-cli
pip install -e ".[dev]"
gemini extensions install .
```

### 🗑️ Uninstallation

```bash
gemini extensions uninstall ralph-gemini-cli
pip uninstall ralph-gemini-cli
```

## 🚀 How to Use (The "Ralph Loop")

A Ralph Loop follows four stages: **Start**, **Iterate**, **Verify**, and **Finish**.

### 1. Start a Loop

```bash
ralph start "Build a Python script that scrapes headlines from news.ycombinator.com" \
  --max-iterations 10 \
  --completion-promise "ALL TESTS PASS"
```

- `-m, --max-iterations <N>`: Stop automatically after `N` iterations (`0` = unlimited).
- `-p, --completion-promise <TEXT>`: Phrase that signals genuine completion via `<promise>TEXT</promise>`.
- `-f, --force`: Replace an already-active loop (otherwise `ralph start` refuses to clobber active work).

### 2. Iterate & Track Progress

```bash
ralph iterate --summary "Added RSS parser and unit tests"
ralph status
ralph history
```

### 3. Verify Completion or Finish

```bash
# Check output text (or pipe via stdin) for the completion promise
ralph check "<promise>ALL TESTS PASS</promise>" --summary "Verified with pytest"

# Or mark complete / cancel / resume explicitly
ralph complete --summary "Delivered final implementation"
ralph cancel
ralph resume
```

### 4. Machine-Readable JSON & Custom State Paths

Every subcommand supports `--json` and `--state-file <PATH>`, and can be run via `ralph`, `python -m ralph_loop`, or `python -m ralph_loop.cli`:

```bash
ralph status --json --state-file /tmp/custom-loop.md
```

## 💻 Command Reference

| CLI Command | Slash Command | Description |
| :--- | :--- | :--- |
| `ralph start <prompt>` | `/ralph-loop` | Start a new loop (guards active loops unless `--force` is passed). |
| `ralph iterate -s <summary>` | `/ralph-iterate` | Advance to the next iteration and append a timestamped history entry. |
| `ralph status` | `/ralph-status` | Show active status, progress percentage, promise, and prompt. |
| `ralph history` | `/ralph-history` | Show all recorded iteration summaries and timestamps. |
| `ralph resume` | `/ralph-resume` | Resume a previously stopped loop. |
| `ralph cancel` | `/ralph-cancel` | Stop the active loop immediately. |
| `ralph complete [-s <summary>]` | - | Mark the loop completed with an optional final summary. |
| `ralph check [text]` | - | Check text or stdin for `<promise>...</promise>` and complete if matched. |

## 📁 Configuration & State

The extension persists state atomically at `.gemini/ralph-loop.local.md` (YAML frontmatter + Markdown prompt body) using JSON-escaped scalar strings so quotes, backslashes, and newlines in summaries round-trip safely.

## 🛠️ Development

```bash
pip install -e ".[dev]"
ruff check .
ruff format --check .
mypy src tests
pytest -v
```

## 📄 License

Apache License 2.0 – see [LICENSE](LICENSE).
