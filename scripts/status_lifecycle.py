#!/usr/bin/env python3
"""Safely manage an existing YAML frontmatter status in Markdown files.

Commands: check, reopen, ready, approve, done. Each command prints a JSON
report to stdout. Exit code 0 covers success and skipped files, exit code 2
covers errors reported on stderr; the file is never modified on error. A skipped
result means the file was not changed. Permission bits are preserved, read-only
files and symlinks are refused, and an optional --evidence string is echoed
back in the report. Python standard library only. Does not set versions or make
approval decisions.
"""

import argparse
import codecs
import json
import os
import re
import stat
import sys
import tempfile
from pathlib import Path

VERSION = re.compile(r'(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\Z')
# A real YAML mapping key requires whitespace (or end of line) after the colon;
# 'status:draft' is a plain scalar in YAML, not a mapping, so it is not a field.
KEY = re.compile(r'^(?P<key>status|version)[ \t]*:(?=[ \t]|\Z)')
# An inline comment must be preceded by whitespace; 'draft#next' is a single
# scalar in YAML and therefore not an accepted simple scalar value.
FIELD = re.compile(r'^(?P<prefix>(?:status|version)[ \t]*:[ \t]*)(?P<quote>[\'\"]?)(?P<value>[^\'\"#\r\n\x0b\x0c\x1c\x1d\x1e\x85\u2028\u2029]*?)(?P=quote)(?P<suffix>(?:[ \t]+#.*|[ \t]*))$')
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
    except FileNotFoundError as exc:
        raise StatusError(f'File not found: {path}') from exc
    except IsADirectoryError as exc:
        raise StatusError(f'Not a file: {path}') from exc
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
    the same directory. A read-only file or symlink is never overwritten, and
    the original permission bits are carried over to the replacement file.
    """
    path = doc['path']
    if path.is_symlink():
        raise StatusError(f'Refusing to modify symlink: {path}')
    index = doc['status_index']
    m = doc['status_match']
    old_line = doc['lines'][index]
    try:
        mode = stat.S_IMODE(os.stat(path).st_mode)
    except OSError as exc:
        raise StatusError(f'Cannot stat file: {exc}') from exc
    if not mode & stat.S_IWUSR:
        raise StatusError(f'File is read-only, refusing to overwrite: {path}')
    eol = ('\r\n' if old_line.endswith('\r\n') else '\n' if old_line.endswith('\n')
           else '\r' if old_line.endswith('\r') else '')
    quote = m.group('quote')
    lines = list(doc['lines'])
    lines[index] = f'{m.group("prefix")}{quote}{new_status}{quote}{m.group("suffix")}{eol}'
    payload = ''.join(lines).encode('utf-8')
    if doc['bom']:
        payload = codecs.BOM_UTF8 + payload
    tmp = None
    try:
        fd, tmp_name = tempfile.mkstemp(prefix=f'.{path.name}.', suffix='.tmp', dir=path.parent)
        tmp = Path(tmp_name)
        with os.fdopen(fd, 'wb') as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(tmp, mode)
        os.replace(tmp, path)
        tmp = None
    except OSError as exc:
        raise StatusError(f'Cannot write file: {exc}') from exc
    finally:
        if tmp is not None:
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass


def version_tuple(v):
    """Return the numeric components of a validated 'MAJOR.MINOR.PATCH' string."""
    return tuple(map(int, v.split('.')))


def main(argv=None):
    """Run the command line interface and return the process exit code.

    Returns 0 for a successful or skipped operation, 2 for an error reported
    on stderr.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for cmd in ('check', 'reopen', 'ready', 'approve', 'done'):
        p = sub.add_parser(cmd)
        p.add_argument('file', type=Path)
        if cmd != 'check':
            p.add_argument('--dry-run', action='store_true')
            p.add_argument('--expect-status', choices=STATUSES)
        if cmd == 'reopen':
            p.add_argument('--previous-version')
        if cmd == 'ready':
            p.add_argument('--criteria-verified', action='store_true')
        if cmd in ('reopen', 'ready', 'approve', 'done'):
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
        version_regression = False
        if a.command != 'check' and a.expect_status is not None and old != a.expect_status:
            raise StatusError(f'Status conflict: expected {a.expect_status}, found {old}')
        if a.command == 'reopen':
            if old == 'draft':
                raise StatusError('reopen requires previous status ready, approved or done')
            new = 'draft'
            reason = 'Status reopened for renewed review'
            if a.previous_version is not None:
                if VERSION.fullmatch(a.previous_version) is None:
                    raise StatusError('Invalid previous SemVer version')
                if d['version'] is not None and VERSION.fullmatch(d['version']) is not None:
                    version_regression = version_tuple(d['version']) < version_tuple(a.previous_version)
                    if version_regression:
                        reason += f'; version regression detected ({a.previous_version} -> {d["version"]})'
                    else:
                        reason += f'; version {a.previous_version} -> {d["version"]}'
                else:
                    reason += '; current version not comparable'
        elif a.command == 'ready':
            criteria_ok = a.criteria_verified and bool(a.evidence.strip())
            if not (criteria_ok or a.human_approved):
                raise StatusError('ready requires verified criteria with evidence, or explicit human approval')
            if criteria_ok and not a.human_approved and old != 'draft':
                raise StatusError('ready via criteria verification requires previous status draft')
            new = 'ready'
            reason = ('External complete criteria verification confirmed' if criteria_ok
                      else 'External explicit human instruction confirmed')
        elif a.command == 'approve':
            if not a.human_approved:
                raise StatusError('approved requires explicit human approval')
            new = 'approved'
            reason = 'External explicit human approval confirmed'
        elif a.command == 'done':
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
        if a.command == 'reopen':
            result['previous_version'] = a.previous_version
            result['version_regression'] = version_regression
        evidence = getattr(a, 'evidence', '')
        if evidence:
            result['evidence'] = evidence
        print(json.dumps(result, ensure_ascii=False, sort_keys=True))
        return 0
    except StatusError as exc:
        print(f'Error: {exc}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
