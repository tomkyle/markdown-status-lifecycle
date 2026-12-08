# markdown-status-lifecycle

An [agent skill](https://agentskills.io) that checks and manages an existing status (`draft`, `ready`, `approved`, `done`) in the YAML frontmatter of Markdown files — without ever introducing one.

- `status` must already exist at the top level of the frontmatter; files without it are left untouched, and a `skipped` report always means nothing was written.
- Only the `status` value changes; formatting, line endings, permission bits, and all other content are preserved. Read-only files are refused rather than overwritten.
- Forward steps follow an explicit human order or an accepted proposal; after substantive changes the agent re-assesses continued validity and may demote to `draft` on its own, with mandatory reporting.

## Install

```bash
npx skills add tomkyle/markdown-status-lifecycle@v1.1.0
```

Works with OpenCode, Claude Code, Codex, Cursor, and [75+ other agents](https://github.com/vercel-labs/skills/blob/main/docs/agents.md).


## Helper script

```bash
python3 scripts/status_lifecycle.py check dokument.md
python3 scripts/status_lifecycle.py reopen dokument.md --previous-version 0.3.1
python3 scripts/status_lifecycle.py ready dokument.md --human-approved --evidence "Order: ..."
python3 scripts/status_lifecycle.py done dokument.md --human-approved --dry-run
```

`check` is read-only; `reopen` demotes `ready` / `approved` / `done` to `draft` (agent-initiated); `ready`, `approve`, and `done` require `--human-approved`, which on explicit order permits any previous status, including skipped steps and demotions. An optional `--evidence` string is echoed back as an `evidence` field in the report. Files without a `status` key or frontmatter are reported as `skipped` and never modified; a `skipped` result means the file was not changed. Permission bits are preserved and read-only files are refused.

## Tests

```bash
python3 -m unittest discover -s tests -v
```

## License

MIT — see [LICENSE](LICENSE).
