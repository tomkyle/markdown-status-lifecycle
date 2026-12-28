# markdown-status-lifecycle

An [agent skill](https://agentskills.io) that checks and manages an existing status (`draft`, `ready`, `approved`, `done`) in the YAML frontmatter of Markdown files — without ever introducing one.

- `status` must already exist at the top level of the frontmatter; files without it are left untouched, and a `skipped` report always means nothing was written.
- Only the `status` value changes; formatting, line endings, permission bits, and all other content are preserved. Read-only files and symlinks are refused rather than overwritten.
- Forward steps follow an explicit human order or an accepted proposal; after substantive changes the agent re-assesses continued validity and may demote to `draft` on its own, with mandatory reporting.

## Install

```bash
npx skills add tomkyle/markdown-status-lifecycle@v1.3.1
```

Should work with any modern [agent environment](https://github.com/vercel-labs/skills/blob/main/docs/agents.md). Status changes use the bundled Python script and need Python 3 and shell access; only if the script cannot be run at all may the skill fall back to a manual, byte-preserving edit under the documented exception rules. Script errors (exit code 2) are never bypassed.


## Helper script

Whenever the script can be run, status changes must go through `scripts/status_lifecycle.py`. A `skipped` result is not an error and never triggers a fallback; neither does exit code 2 (read-only file, symlink, invalid status, expectation conflict, missing approval, or write error).

```bash
python3 scripts/status_lifecycle.py check dokument.md
python3 scripts/status_lifecycle.py reopen dokument.md --expect-status approved --previous-version 0.3.1 --evidence "Reason: ..."
python3 scripts/status_lifecycle.py ready dokument.md --expect-status draft --criteria-verified --evidence "Review: ..."
python3 scripts/status_lifecycle.py ready dokument.md --expect-status draft --human-approved --evidence "Order: ..."
python3 scripts/status_lifecycle.py done dokument.md --expect-status approved --human-approved --dry-run
```

### Commands

- `check` is read-only
- `reopen` demotes `ready` / `approved` / `done` to `draft` (agent-initiated)
- `ready` is reachable from `draft` via `--criteria-verified` with non-empty `--evidence`, or via `--human-approved`
- `approve` and `done` always require `--human-approved`, which on explicit order permits any previous status, including skipped steps and demotions. 

All mutating commands accept `--expect-status` and `--evidence`; the skill protocol requires `--expect-status` on every mutation and `--evidence` for every human order. An `--evidence` string is echoed back as an `evidence` field in the report. 

### Skipped and Error Handling

Files without a `status` key or frontmatter are reported as `skipped` and never modified. A `skipped` result means the file was not changed. Permission bits are preserved. Read-only files and symlinks are refused. 

- Exit code 0 covers success and skipped files
- Exit code 2 reports an error on stderr and leaves the file unchanged. 

### Manual Fallback

Manual fallback is allowed only when the script cannot be started at all, must follow the same form, byte-preservation, and approval rules, and must be reported as a manual change after re-reading the file.

## Tests

```bash
python3 -m unittest discover -s tests -v
```

## License

MIT — see [LICENSE](LICENSE).
