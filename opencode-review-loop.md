# Handoff: Sending Messages to an Active OpenCode Session

Use this guide to run a **generate → review → fix** loop with an active OpenCode TUI session (plain `opencode` already shares a local background server — no `--port` or `opencode serve` needed).

## Key Rules / Gotchas

1. **Working directory matters:** OpenCode scopes sessions by current working directory. Run `opencode` commands from the same repo directory where the user started `opencode`.
2. **Always close stdin (prevents hangs):** In non-interactive shells, `opencode run` waits for stdin EOF before sending. Always pipe either `Write-Output ""` or the review text itself into `opencode run`.
3. **Run outside the terminal sandbox:** `opencode` writes to `C:\Users\Rasmus\.local\share\opencode\log\opencode.log` and talks to its local background service (`opencode service status`, e.g. `http://127.0.0.1:28894`), so `opencode` commands require `BypassSandbox: true`.
4. **Allow time for local models:** Set `NotificationTimeoutSeconds` (e.g. `60`–`180`) on `opencode run` calls that ask the model to edit code.

## Commands (Windows PowerShell)

### 1. List sessions in the current directory
```powershell
opencode session list
```

### 2. Send a quick ping / short message
```powershell
Write-Output "" | opencode run --session <session-id> "Your message here"
```

### 3. Send a multi-line code review (recommended)
Piping a file or here-string both closes stdin and avoids PowerShell quoting issues:
```powershell
Get-Content -Raw .\review.md | opencode run --session <session-id> "Address this code review:"
```
Or inline with a PowerShell single-quoted here-string:
```powershell
@'
Code review:
1. ...
2. ...
'@ | opencode run --session <session-id> "Please fix these items:"
```

## Review Loop
1. Inspect changes (`git diff`, read modified files, run build/tests).
2. Pipe a concise, actionable review into `opencode run --session <session-id>`.
3. Wait for `opencode run` to finish (the exchange streams live in the user's open OpenCode TUI).
4. Re-check `git diff` and tests; repeat until clean.
