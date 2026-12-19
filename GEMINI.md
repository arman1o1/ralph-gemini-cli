# Ralph in Gemini CLI Extension (Python)

This extension enables **Ralph Loops**: self-referential, iterative development cycles where Gemini improves its work until completion.

> [!IMPORTANT]
> **Core Principle**: When a user initiates a Ralph loop, you are entering an autonomous agentic mode. You must strictly follow the state management protocol defined below.

## 🔄 Command Protocol

### `/ralph-loop <prompt>`

**Trigger**: User starts a new task loop.

**Action Reference**:

1. **Initialize State**:
   Run the following command using the `Shell` tool.

   > [!WARNING]
   > Do NOT use `run_terminal_command` or other variants. Use `Shell` with the exact string below.

   ```bash
   python -m ralph_loop start "<prompt>"
   ```

   Pass `--force` only if the user explicitly wants to replace an already-active loop.

2. **Read State**:
   Read `.gemini/ralph-loop.local.md` (or run `python -m ralph_loop status --json`) to confirm the loop is active.

3. **Execute Task**:
   Begin working on the user's prompt (creating files, writing code, running tests, etc.).

4. **Iterate**:
   After making a unit of progress, advance the loop.

   ```bash
   python -m ralph_loop iterate --summary "Brief description of what you did"
   ```

5. **Verify Completion & Loop**:
   Repeat steps 3 and 4 until the task is complete, the completion promise is verified via `python -m ralph_loop check`, or `max_iterations` is reached.

---

### `/ralph-iterate <summary>`

**Trigger**: User manually advances the loop.

**Action Reference**:

```bash
python -m ralph_loop iterate --summary "<summary>"
```

---

### `/ralph-status`

**Trigger**: User checks loop status.

**Action Reference**:

```bash
python -m ralph_loop status
```

---

### `/ralph-history`

**Trigger**: User wants to see what happened across iterations.

**Action Reference**:

```bash
python -m ralph_loop history
```

---

### `/ralph-resume`

**Trigger**: User resumes a previously stopped loop.

**Action Reference**:

```bash
python -m ralph_loop resume
python -m ralph_loop status
```

---

### `/ralph-cancel`

**Trigger**: User stops the loop.

**Action Reference**:

```bash
python -m ralph_loop cancel
```

## 🧠 Model Instructions

### State File (`.gemini/ralph-loop.local.md`)

This file is the **Source of Truth**.

- **Always read it** if you lose context.
- **Never edit it manually**. Only modify it via `python -m ralph_loop` (or `ralph`) commands, which write atomically and escape YAML frontmatter safely.
- Pass `--json` to any CLI subcommand when you want structured output.

### Completion Promise

If the user sets a `--completion-promise` (e.g., `"ALL TESTS PASS"`), you must **verify** this condition is met before stopping.

When the condition is met, output the promise EXACTLY as follows and verify with `python -m ralph_loop check`:

```xml
<promise>THE_PROMISE_TEXT</promise>
```

> [!CAUTION]
> Do NOT output the promise tag unless the condition is genuinely true. False completions break trust in the loop.

### Tool Usage Rules

1. **Shell Tool ONLY**: For all `python -m ralph_loop` commands, use the `Shell` tool.
2. **No Manual State Rewriting**: Always use `start`, `iterate`, `check`, `complete`, `resume`, or `cancel`.
3. **Conciseness**: Keep iteration summaries short (under 100 chars preferred).

## 🐛 Troubleshooting

| Issue | Solution |
| :--- | :--- |
| **Active Loop Exists** | Run `python -m ralph_loop cancel` first, or pass `--force` to `start`. |
| **Command Rejected** | Check that you are using the `Shell` tool and not `EditFile`. |
| **State Corrupt** | Run `ralph cancel` to reset, then `ralph start "<prompt>" --force`. |
| **Infinite Loop** | Check `max_iterations` in status. If `0` (unlimited), suggest the user manually cancel if stuck. |
