# markdown-status-lifecycle

An [agent skill](https://agentskills.io) that checks and manages an existing status (`draft`, `ready`, `approved`, `done`) in the YAML frontmatter of Markdown files — without ever introducing one.

- `status` must already exist at the top level of the frontmatter; files without it are left untouched.
- Only the `status` value changes; formatting, line endings, and all other content are preserved byte-exactly.
- Forward steps follow an explicit human order or an accepted proposal; after substantive changes the agent re-assesses continued validity and may demote to `draft` on its own, with mandatory reporting.

## Install

```bash
npx skills add tomkyle/markdown-status-lifecycle@v1.0.0
```

Works with OpenCode, Claude Code, Codex, Cursor, and [75+ other agents](https://github.com/vercel-labs/skills/blob/main/docs/agents.md).


## Helper script

```bash
python3 scripts/status_lifecycle.py check dokument.md
python3 scripts/status_lifecycle.py reopen dokument.md --previous-version 0.3.1
python3 scripts/status_lifecycle.py ready dokument.md --human-approved
python3 scripts/status_lifecycle.py done dokument.md --human-approved --dry-run
```

`check` is read-only; `reopen` demotes `ready` / `approved` / `done` to `draft` (agent-initiated); `ready`, `approve`, and `done` require `--human-approved`, which on explicit order permits any previous status, including skipped steps and demotions. Files without a `status` key or frontmatter are reported as `skipped` and never modified.

## Tests

```bash
python3 -m unittest discover -s tests -v
```

## License

MIT — see [LICENSE](LICENSE).
