#!/usr/bin/env python3
"""Safely manage an existing YAML frontmatter status in Markdown files.

Commands: check, prepare, changed, ready, approve, done. Each command prints a
JSON report to stdout. Exit code 0 covers success and skipped files, exit code
2 covers errors reported on stderr; the file is never modified on error.
Python standard library only. Does not set versions or make approval decisions.
"""

import argparse
import codecs
import json
import os
import re
import sys
from pathlib import Path

VERSION = re.compile(r'(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\Z')
KEY = re.compile(r'^(?P<key>status|version)[ \t]*:')
FIELD = re.compile(r'^(?P<prefix>(?:status|version)[ \t]*:[ \t]*)(?P<quote>[\'\"]?)(?P<value>[^\'\"#\r\n\x0b\x0c\x1c\x1d\x1e\x85\u2028\u2029]*?)(?P=quote)(?P<suffix>[ \t]*(?:#.*)?)$')
STATUSES = ('draft', 'ready', 'approved', 'done')


class StatusError(Exception):
    """Raised when a status operation must not proceed; the file is left unchanged."""


def parse_field(line):
    """Match one frontmatter field line in the supported simple YAML scalar form.

    Returns the full regex match and the stripped scalar value; raises
    StatusError for anything but a plain or single- or double-quoted scalar.
    """
    m = FIELD.fullmatch(line.rstrip('\r\n'))
    if m is None:
        raise StatusError('Frontmatter field has no supported simple YAML scalar form')
    return m, m.group('value').strip()


def load(path):
    """Read a Markdown file and locate its existing frontmatter status.

    Returns a dict with the file lines, BOM flag, status line index and match,
    status value, version value and version occurrence count. Returns
    {'skipped': <reason>, 'path': path} instead for non-Markdown files and for
    files without frontmatter or without a status field, with reason being one
    of 'not_markdown', 'no_frontmatter', 'missing_status'.

    Raises StatusError for unreadable files, a missing closing frontmatter
    delimiter, duplicate status fields and invalid or unsupported status values.
    """
    if path.suffix.lower() not in ('.md', '.markdown'):
        return {'skipped': 'not_markdown', 'path': path}
    try:
        raw = path.read_bytes()
        s = raw.decode('utf-8-sig')
    except (OSError, UnicodeError) as exc:
        raise StatusError(f'File is not readable as UTF-8: {exc}') from exc
    bom = raw.startswith(codecs.BOM_UTF8)
    lines = s.splitlines(keepends=True)
    if not lines or lines[0].rstrip('\r\n') != '---':
        return {'skipped': 'no_frontmatter', 'path': path}
    closing = next((i for i in range(1, len(lines)) if lines[i].rstrip('\r\n') == '---'), None)
    if closing is None:
        raise StatusError('Closing YAML frontmatter delimiter is missing')
    matches = {key: [] for key in ('status', 'version')}
    for i in range(1, closing):
        match = KEY.match(lines[i].rstrip('\r\n'))
        if match:
            matches[match.group('key')].append(i)
    if len(matches['status']) > 1:
        raise StatusError('Duplicate field: status')
    if not matches['status']:
        return {'skipped': 'missing_status', 'path': path}
    index = matches['status'][0]
    status_match, status = parse_field(lines[index])
    if status not in STATUSES:
        raise StatusError(f'Invalid status: {status!r}')
    version = None
    if len(matches['version']) == 1:
        try:
            _, version = parse_field(lines[matches['version'][0]])
        except StatusError:
            pass  # Other metadata must not prevent status-only operations.
    return {'path': path, 'lines': lines, 'bom': bom, 'status_index': index,
            'status_match': status_match, 'status': status,
            'version': version, 'version_count': len(matches['version'])}


def write_status(doc, new_status):
    """Replace only the status value in the parsed lines and write the file back.

    Prefix, quotes, inline comment and line ending of the status line are
    preserved, as is every other byte, including a leading UTF-8 BOM and lone
    carriage returns. The file is replaced atomically via a temporary file in
    the same directory.
    """
    index = doc['status_index']
    m = doc['status_match']
    old_line = doc['lines'][index]
    eol = ('\r\n' if old_line.endswith('\r\n') else '\n' if old_line.endswith('\n')
           else '\r' if old_line.endswith('\r') else '')
    quote = m.group('quote')
    doc['lines'][index] = f'{m.group("prefix")}{quote}{new_status}{quote}{m.group("suffix")}{eol}'
    payload = ''.join(doc['lines']).encode('utf-8')
    if doc['bom']:
        payload = codecs.BOM_UTF8 + payload
    tmp = doc['path'].with_name(f'.{doc["path"].name}.{os.getpid()}.tmp')
    try:
        tmp.write_bytes(payload)
        os.replace(tmp, doc['path'])
    finally:
        tmp.unlink(missing_ok=True)


def version_tuple(v):
    """Return the numeric components of a validated 'MAJOR.MINOR.PATCH' string."""
    return tuple(map(int, v.split('.')))


def status_after_change(status, change_kind):
    """Return the status after a change of the given kind.

    A substantive change reopens ready, approved or done as draft; a formal
    change never alters the status.
    """
    return 'draft' if change_kind == 'substantive' and status in ('ready', 'approved', 'done') else status


def main(argv=None):
    """Run the command line interface and return the process exit code.

    Returns 0 for a successful or skipped operation, 2 for an error reported
    on stderr.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for cmd in ('check', 'prepare', 'changed', 'ready', 'approve', 'done'):
        p = sub.add_parser(cmd)
        p.add_argument('file', type=Path)
        if cmd != 'check':
            p.add_argument('--dry-run', action='store_true')
            p.add_argument('--expect-status', choices=STATUSES)
        if cmd in ('prepare', 'changed'):
            p.add_argument('--change-kind', choices=('formal', 'substantive'), required=True)
        if cmd == 'changed':
            p.add_argument('--previous-version')
        if cmd == 'ready':
            p.add_argument('--criteria-verified', action='store_true')
            p.add_argument('--evidence', default='')
        if cmd in ('ready', 'approve', 'done'):
            p.add_argument('--human-approved', action='store_true')
    a = parser.parse_args(argv)
    try:
        d = load(a.file)
        if 'skipped' in d:
            print(json.dumps({'file': str(a.file), 'command': a.command,
                              'result': 'skipped', 'reason': d['skipped'],
                              'status_changed': False}, ensure_ascii=False, sort_keys=True))
            return 0
        old = d['status']
        new = old
        reason = 'No status change required'
        if a.command != 'check' and a.expect_status is not None and old != a.expect_status:
            raise StatusError(f'Status conflict: expected {a.expect_status}, found {old}')
        if a.command == 'prepare':
            new = status_after_change(old, a.change_kind)
            reason = f'Change kind: {a.change_kind} (before editing)'
        elif a.command == 'changed':
            new = status_after_change(old, a.change_kind)
            reason = f'Change kind: {a.change_kind} (after editing)'
            if a.previous_version is not None:
                if VERSION.fullmatch(a.previous_version) is None:
                    raise StatusError('Invalid previous SemVer version')
                if d['version'] is not None and VERSION.fullmatch(d['version']) is not None:
                    if version_tuple(d['version']) < version_tuple(a.previous_version):
                        raise StatusError('Current version is lower than the previous version')
                    reason += f'; version {a.previous_version} -> {d["version"]}'
                else:
                    reason += '; current version not comparable'
        elif a.command == 'ready':
            if old in ('approved', 'done'):
                raise StatusError(f'{old} must not be reset directly to ready')
            criteria_ok = a.criteria_verified and bool(a.evidence.strip())
            if not (criteria_ok or a.human_approved):
                raise StatusError('ready requires verified criteria with evidence, or explicit human approval')
            new = 'ready'
            reason = ('External complete criteria verification confirmed' if criteria_ok
                      else 'External explicit human instruction confirmed')
        elif a.command == 'approve':
            if old != 'ready':
                raise StatusError('approved requires previous status ready')
            if not a.human_approved:
                raise StatusError('approved requires explicit human approval')
            new = 'approved'
            reason = 'External explicit human approval confirmed'
        elif a.command == 'done':
            if old not in ('ready', 'approved'):
                raise StatusError('done requires previous status ready or approved')
            if not a.human_approved:
                raise StatusError('done requires explicit human approval')
            new = 'done'
            reason = 'External explicit human approval of completion confirmed'
        would_change = old != new
        dry_run = getattr(a, 'dry_run', False)
        if would_change and not dry_run:
            write_status(d, new)
        result = {
            'file': str(a.file), 'command': a.command,
            'version': d['version'], 'old_status': old, 'new_status': new,
            'status_changed': bool(would_change and not dry_run),
            'would_change': would_change, 'dry_run': dry_run,
            'reason': reason,
        }
        if a.command == 'changed':
            result['previous_version'] = a.previous_version
        print(json.dumps(result, ensure_ascii=False, sort_keys=True))
        return 0
    except StatusError as exc:
        print(f'Error: {exc}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
