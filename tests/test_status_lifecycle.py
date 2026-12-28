"""Behaviour tests for scripts/status_lifecycle.py.

Run from the skill directory: python3 -m unittest discover -s tests -v.
"""
import contextlib
import importlib.util
import io
import json
import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / 'scripts' / 'status_lifecycle.py'
SPEC = importlib.util.spec_from_file_location('status_lifecycle', SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class StatusLifecycleTests(unittest.TestCase):
    """CLI behaviour tests: transitions, gates, preservation, skips, errors."""

    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.file = Path(t.name) / 'document.md'

    def doc(self, status='approved', version='0.3.1', raw=None):
        """Write a frontmatter fixture with the given status and version."""
        if raw is None:
            raw = (f'---\nname: "Example"\nversion: "{version}"\n'
                   f'status: "{status}" # keep\n---\n\n# Body\n').encode('utf-8')
        self.file.write_bytes(raw)
        return raw

    def run_cli(self, *args, ok=True):
        """Run the CLI, assert the expected exit code and return the output."""
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = MODULE.main(list(args))
        if ok:
            self.assertEqual(code, 0, err.getvalue())
            return json.loads(out.getvalue())
        self.assertEqual(code, 2, err.getvalue())
        return err.getvalue()

    def test_check_never_writes(self):
        content = self.doc()
        r = self.run_cli('check', str(self.file))
        self.assertEqual(r['old_status'], 'approved')
        self.assertFalse(r['status_changed'])
        self.assertEqual(self.file.read_bytes(), content)

    def test_non_markdown_skipped_for_all_commands_without_reading(self):
        commands = [
            ('reopen',),
            ('reopen', '--previous-version', '0.1.0'),
            ('ready', '--criteria-verified', '--evidence', 'Review'),
            ('approve', '--human-approved'),
            ('done', '--human-approved'),
        ]
        for suffix in ('.svg', '.html', '.png', '.txt'):
            path = self.file.with_suffix(suffix)
            content = b'\xff\xfe\x00not UTF-8'
            path.write_bytes(content)
            for command, *options in commands:
                with self.subTest(suffix=suffix, command=command):
                    r = self.run_cli(command, str(path), *options)
                    self.assertEqual(r['result'], 'skipped')
                    self.assertEqual(r['reason'], 'not_markdown')
                    self.assertFalse(r['status_changed'])
                    self.assertEqual(path.read_bytes(), content)

    def test_missing_non_markdown_skipped_but_missing_markdown_is_error(self):
        path = self.file.with_suffix('.svg')
        self.assertEqual(self.run_cli('check', str(path))['reason'], 'not_markdown')
        self.assertFalse(path.exists())
        self.run_cli('check', str(self.file), ok=False)

    def test_markdown_extensions_remain_case_insensitive(self):
        for suffix in ('.MD', '.markdown', '.MARKDOWN'):
            with self.subTest(suffix=suffix):
                path = self.file.with_suffix(suffix)
                content = b'---\nstatus: draft\n---\n'
                path.write_bytes(content)
                self.assertEqual(self.run_cli('check', str(path))['old_status'], 'draft')
                self.assertEqual(path.read_bytes(), content)

    def test_reopen_demotes_ready_approved_and_done(self):
        for status in ('ready', 'approved', 'done'):
            with self.subTest(status=status):
                self.doc(status=status)
                r = self.run_cli('reopen', str(self.file))
                self.assertEqual(r['old_status'], status)
                self.assertEqual(r['new_status'], 'draft')
                self.assertTrue(r['status_changed'])
                self.assertIn(b'status: "draft"', self.file.read_bytes())

    def test_reopen_from_draft_is_error(self):
        content = self.doc(status='draft')
        self.run_cli('reopen', str(self.file), ok=False)
        self.assertEqual(self.file.read_bytes(), content)

    def test_reopen_reports_version_transition(self):
        self.doc(version='0.3.2')
        r = self.run_cli('reopen', str(self.file), '--previous-version', '0.3.1')
        self.assertIn('version 0.3.1 -> 0.3.2', r['reason'])
        self.assertEqual(r['previous_version'], '0.3.1')
        self.assertEqual(r['new_status'], 'draft')

    def test_reopen_equal_version_allowed(self):
        content = self.doc()
        r = self.run_cli('reopen', str(self.file), '--previous-version', '0.3.1')
        self.assertEqual(r['new_status'], 'draft')
        self.assertTrue(r['status_changed'])
        self.assertIn('version 0.3.1 -> 0.3.1', r['reason'])
        self.assertEqual(self.file.read_bytes(), content.replace(b'status: "approved"', b'status: "draft"'))

    def test_reopen_older_previous_version_is_warning_not_error(self):
        content = self.doc(version='0.3.1')
        r = self.run_cli('reopen', str(self.file), '--previous-version', '0.4.0')
        self.assertEqual(r['new_status'], 'draft')
        self.assertTrue(r['status_changed'])
        self.assertTrue(r['version_regression'])
        self.assertIn('version regression detected', r['reason'])
        self.assertEqual(self.file.read_bytes(), content.replace(b'approved', b'draft'))

    def test_reopen_invalid_previous_version_rejected(self):
        content = self.doc()
        self.run_cli('reopen', str(self.file), '--previous-version', '0.3', ok=False)
        self.assertEqual(self.file.read_bytes(), content)

    def test_reopen_works_without_version(self):
        content = b'---\nstatus: approved\n---\nbody\n'
        self.doc(raw=content)
        r = self.run_cli('reopen', str(self.file))
        self.assertEqual(r['new_status'], 'draft')
        self.assertTrue(r['status_changed'])
        self.assertIsNone(r['previous_version'])
        self.assertIsNone(r['version'])
        self.assertEqual(self.file.read_bytes(), content.replace(b'approved', b'draft'))

    def test_reopen_non_semver_version_not_comparable(self):
        content = b'---\nversion: internal\nstatus: approved\n---\n'
        self.doc(raw=content)
        r = self.run_cli('reopen', str(self.file), '--previous-version', '0.1.0')
        self.assertIn('not comparable', r['reason'])
        self.assertEqual(r['new_status'], 'draft')
        self.assertEqual(self.file.read_bytes(), content.replace(b'approved', b'draft'))

    def test_ready_requires_evidence(self):
        self.doc(status='draft')
        self.run_cli('ready', str(self.file), '--criteria-verified', ok=False)
        self.run_cli('ready', str(self.file), '--evidence', 'Evidence A', ok=False)
        self.run_cli('ready', str(self.file), ok=False)
        self.assertIn(b'status: "draft"', self.file.read_bytes())
        r = self.run_cli('ready', str(self.file), '--criteria-verified', '--evidence', 'Evidence A')
        self.assertEqual(r['new_status'], 'ready')

    def test_ready_via_criteria_requires_draft(self):
        for status in ('ready', 'approved', 'done'):
            with self.subTest(status=status):
                self.doc(status=status)
                self.run_cli('ready', str(self.file), '--criteria-verified', '--evidence', 'Evidence', ok=False)
                self.assertIn(f'status: "{status}"'.encode(), self.file.read_bytes())

    def test_ready_via_human_order_allowed_from_any_status(self):
        for status in ('draft', 'ready', 'approved', 'done'):
            with self.subTest(status=status):
                self.doc(status=status)
                r = self.run_cli('ready', str(self.file), '--human-approved')
                self.assertEqual(r['new_status'], 'ready')
                self.assertEqual(r['reason'], 'External explicit human instruction confirmed')
                self.assertIn(b'status: "ready"', self.file.read_bytes())

    def test_approve_requires_human(self):
        self.doc(status='ready')
        self.run_cli('approve', str(self.file), ok=False)
        r = self.run_cli('approve', str(self.file), '--human-approved')
        self.assertEqual(r['new_status'], 'approved')

    def test_approve_via_human_order_allowed_from_any_status(self):
        for status in ('draft', 'ready', 'approved', 'done'):
            with self.subTest(status=status):
                self.doc(status=status)
                r = self.run_cli('approve', str(self.file), '--human-approved')
                self.assertEqual(r['new_status'], 'approved')
                self.assertEqual(r['reason'], 'External explicit human approval confirmed')
                self.assertIn(b'status: "approved"', self.file.read_bytes())

    def test_done_requires_human(self):
        self.doc(status='ready')
        self.run_cli('done', str(self.file), ok=False)
        self.assertIn(b'status: "ready"', self.file.read_bytes())
        r = self.run_cli('done', str(self.file), '--human-approved')
        self.assertEqual(r['new_status'], 'done')

    def test_done_via_human_order_allowed_from_any_status(self):
        for status in ('draft', 'ready', 'approved', 'done'):
            with self.subTest(status=status):
                self.doc(status=status)
                r = self.run_cli('done', str(self.file), '--human-approved')
                self.assertEqual(r['new_status'], 'done')
                self.assertEqual(r['reason'], 'External explicit human approval of completion confirmed')
                self.assertIn(b'status: "done"', self.file.read_bytes())

    def test_check_works_without_version(self):
        content = b'---\nstatus: draft\n---\nbody\n'
        self.doc(raw=content)
        r = self.run_cli('check', str(self.file))
        self.assertEqual(r['old_status'], 'draft')
        self.assertIsNone(r['version'])
        self.assertEqual(self.file.read_bytes(), content)

    def test_ready_and_approve_work_without_version(self):
        self.doc(raw=b'---\nstatus: draft\n---\n')
        r = self.run_cli('ready', str(self.file), '--criteria-verified', '--evidence', 'Review')
        self.assertEqual(r['new_status'], 'ready')
        r = self.run_cli('approve', str(self.file), '--human-approved')
        self.assertEqual(r['new_status'], 'approved')

    def test_other_metadata_cannot_block_status_operations(self):
        content = b'---\nversion: [invalid, yaml]\nstatus: approved\n---\n'
        self.doc(raw=content)
        r = self.run_cli('check', str(self.file))
        self.assertEqual(r['old_status'], 'approved')
        r = self.run_cli('reopen', str(self.file))
        self.assertEqual(r['new_status'], 'draft')
        self.assertEqual(self.file.read_bytes(), content.replace(b'approved', b'draft'))
        self.doc(raw=b'---\nversion: internal\nstatus: done\n---\n')
        r = self.run_cli('reopen', str(self.file), '--previous-version', '0.1.0')
        self.assertIn('not comparable', r['reason'])
        self.assertEqual(r['old_status'], 'done')

    def test_duplicate_version_does_not_block_reopen(self):
        content = b'---\nversion: 1.0.0\nversion: 2.0.0\nstatus: approved\n---\n'
        self.doc(raw=content)
        self.assertEqual(self.run_cli('check', str(self.file))['old_status'], 'approved')
        r = self.run_cli('reopen', str(self.file), '--previous-version', '1.0.0')
        self.assertEqual(r['new_status'], 'draft')
        self.assertIn('not comparable', r['reason'])
        self.assertEqual(self.file.read_bytes(), content.replace(b'approved', b'draft'))

    def test_missing_status_skipped_without_touching(self):
        content = b'---\nversion: 0.3.1\n---\nbody\n'
        self.doc(raw=content)
        r = self.run_cli('reopen', str(self.file))
        self.assertEqual(r['result'], 'skipped')
        self.assertEqual(self.file.read_bytes(), content)

    def test_no_frontmatter_skipped_without_touching(self):
        content = self.doc(raw=b'# Hello\n')
        r = self.run_cli('reopen', str(self.file))
        self.assertEqual(r['result'], 'skipped')
        self.assertEqual(self.file.read_bytes(), content)

    def test_invalid_status_rejected(self):
        self.doc(status='accepted')
        self.run_cli('check', str(self.file), ok=False)

    def test_duplicate_status_rejected(self):
        self.doc(raw=b'---\nversion: 0.3.1\nstatus: approved\nstatus: ready\n---\n')
        self.run_cli('reopen', str(self.file), ok=False)

    def test_dry_run_is_not_status_changed(self):
        content = self.doc()
        r = self.run_cli('reopen', str(self.file), '--dry-run')
        self.assertTrue(r['would_change'])
        self.assertFalse(r['status_changed'])
        self.assertEqual(self.file.read_bytes(), content)

    def test_crlf_bom_and_quotes_preserved(self):
        content = b'\xef\xbb\xbf---\r\nversion: 0.3.1\r\nstatus: \'approved\' # ok\r\n---\r\nHello\r\n'
        self.doc(raw=content)
        self.run_cli('reopen', str(self.file))
        self.assertEqual(self.file.read_bytes(), content.replace(b"status: 'approved'", b"status: 'draft'"))

    def test_status_expectation_conflict(self):
        content = self.doc()
        self.run_cli('reopen', str(self.file), '--expect-status', 'draft', ok=False)
        self.assertEqual(self.file.read_bytes(), content)

    def test_check_reports_done(self):
        self.doc(raw=b'---\nversion: 0.3.1\nstatus: done\n---\nbody\n')
        r = self.run_cli('check', str(self.file))
        self.assertEqual(r['old_status'], 'done')
        self.assertEqual(r['new_status'], 'done')
        self.assertFalse(r['status_changed'])

    def test_done_dry_run_and_expect_status(self):
        self.doc(status='approved')
        r = self.run_cli('done', str(self.file), '--dry-run', '--human-approved')
        self.assertTrue(r['would_change'])
        self.assertFalse(r['status_changed'])
        self.assertIn(b'status: "approved"', self.file.read_bytes())
        self.run_cli('done', str(self.file), '--expect-status', 'draft', '--human-approved', ok=False)
        r = self.run_cli('done', str(self.file), '--expect-status', 'approved', '--human-approved')
        self.assertEqual(r['new_status'], 'done')

    def test_cr_only_line_endings_preserved(self):
        content = b'---\rstatus: approved\r---\rBody\r'
        self.doc(raw=content)
        r = self.run_cli('reopen', str(self.file))
        self.assertEqual(r['new_status'], 'draft')
        self.assertEqual(self.file.read_bytes(), content.replace(b'approved', b'draft'))

    def test_unicode_line_separator_in_status_rejected_without_touching(self):
        content = '---\nstatus: approved\u2028---\nBody\n'.encode('utf-8')
        self.doc(raw=content)
        self.run_cli('reopen', str(self.file), ok=False)
        self.assertEqual(self.file.read_bytes(), content)

    def test_unreadable_utf8_is_error(self):
        self.doc(raw=b'\xff\xfe broken')
        self.run_cli('check', str(self.file), ok=False)

    def test_unterminated_frontmatter_is_error(self):
        content = b'---\nstatus: approved\nBody without closing delimiter\n'
        self.doc(raw=content)
        self.run_cli('check', str(self.file), ok=False)
        self.assertEqual(self.file.read_bytes(), content)

    def test_whitespace_only_evidence_rejected(self):
        self.doc(status='draft')
        self.run_cli('ready', str(self.file), '--criteria-verified', '--evidence', '   ', ok=False)
        self.assertIn(b'status: "draft"', self.file.read_bytes())

    def test_ready_both_paths_prefer_criteria_reason(self):
        self.doc(status='draft')
        r = self.run_cli('ready', str(self.file), '--criteria-verified', '--evidence', 'Evidence', '--human-approved')
        self.assertEqual(r['reason'], 'External complete criteria verification confirmed')

    def test_permission_bits_preserved(self):
        for mode in (0o600, 0o755, 0o640):
            with self.subTest(mode=oct(mode)):
                content = self.doc(status='approved')
                self.file.chmod(mode)
                self.run_cli('reopen', str(self.file))
                self.assertEqual(stat.S_IMODE(self.file.stat().st_mode), mode)
                self.assertEqual(self.file.read_bytes(), content.replace(b'approved', b'draft'))

    def test_read_only_file_refused_without_touching(self):
        content = self.doc(status='approved')
        self.file.chmod(0o444)
        err = self.run_cli('reopen', str(self.file), ok=False)
        self.assertIn('read-only', err)
        self.assertEqual(self.file.read_bytes(), content)

    def test_check_on_read_only_file_still_works(self):
        content = self.doc(status='approved')
        self.file.chmod(0o444)
        r = self.run_cli('check', str(self.file))
        self.assertEqual(r['old_status'], 'approved')
        self.assertEqual(self.file.read_bytes(), content)

    @unittest.skipIf(not hasattr(os, 'symlink'), 'symlinks are not supported')
    def test_symlink_refused_without_touching_link_or_target(self):
        content = self.doc(status='approved')
        link = self.file.with_name('link.md')
        os.symlink(self.file.name, link)
        self.addCleanup(link.unlink)
        self.assertEqual(self.run_cli('check', str(link))['old_status'], 'approved')
        err = self.run_cli('reopen', str(link), ok=False)
        self.assertIn('symlink', err)
        self.assertTrue(link.is_symlink())
        self.assertEqual(os.readlink(link), self.file.name)
        self.assertEqual(self.file.read_bytes(), content)

    @unittest.skipIf(hasattr(os, 'geteuid') and os.geteuid() == 0,
                     'root bypasses directory permissions')
    def test_unwritable_directory_reported_as_error_without_touching(self):
        content = self.doc(status='approved')
        self.file.parent.chmod(0o555)
        self.addCleanup(self.file.parent.chmod, 0o755)
        err = self.run_cli('reopen', str(self.file), ok=False)
        self.assertIn('Cannot write file', err)
        self.assertEqual(self.file.read_bytes(), content)
        self.assertEqual([p.name for p in self.file.parent.iterdir()], [self.file.name])

    def test_reopen_accepts_evidence(self):
        self.doc(status='approved')
        r = self.run_cli('reopen', str(self.file), '--expect-status', 'approved',
                         '--evidence', 'Anlass: inhaltliche Änderung, Commit abc123')
        self.assertEqual(r['new_status'], 'draft')
        self.assertEqual(r['evidence'], 'Anlass: inhaltliche Änderung, Commit abc123')

    def test_evidence_json_escaping_round_trips(self):
        self.doc(status='approved')
        evidence = 'Order: "set to done" – line 1\nline 2\t\x01 »Zitat«'
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = MODULE.main(['reopen', str(self.file), '--expect-status', 'approved',
                                '--evidence', evidence])
        self.assertEqual(code, 0)
        raw = out.getvalue()
        self.assertEqual(len(raw.splitlines()), 1)
        self.assertEqual(json.loads(raw)['evidence'], evidence)

    def test_human_evidence_logged_in_report(self):
        for command, status, old in (('ready', 'ready', 'draft'),
                                     ('approve', 'approved', 'ready'),
                                     ('done', 'done', 'approved')):
            with self.subTest(command=command):
                self.doc(status=old)
                r = self.run_cli(command, str(self.file), '--human-approved',
                                 '--evidence', 'Order: "set this to done"')
                self.assertEqual(r['new_status'], status)
                self.assertEqual(r['evidence'], 'Order: "set this to done"')

    def test_human_approval_without_evidence_still_allowed(self):
        self.doc(status='draft')
        r = self.run_cli('done', str(self.file), '--human-approved')
        self.assertEqual(r['new_status'], 'done')
        self.assertNotIn('evidence', r)

    def test_status_without_space_is_not_a_field(self):
        content = b'---\nstatus:draft\n---\nbody\n'
        self.doc(raw=content)
        r = self.run_cli('check', str(self.file))
        self.assertEqual(r['result'], 'skipped')
        self.assertEqual(r['reason'], 'missing_status')
        r = self.run_cli('reopen', str(self.file))
        self.assertEqual(r['result'], 'skipped')
        self.assertEqual(self.file.read_bytes(), content)

    def test_hash_without_space_is_rejected_without_touching(self):
        content = b'---\nstatus: draft#next\n---\nbody\n'
        self.doc(raw=content)
        self.run_cli('check', str(self.file), ok=False)
        self.assertEqual(self.file.read_bytes(), content)

    def test_missing_file_reports_not_found_not_utf8(self):
        missing = self.file.with_name('does-not-exist.md')
        err = self.run_cli('check', str(missing), ok=False)
        self.assertIn('not found', err)
        self.assertNotIn('UTF-8', err)

    def test_block_scalars_and_empty_value_are_errors(self):
        for raw in (b'---\nstatus: >\n  draft\n---\nB\n',
                    b'---\nstatus:\n  current: draft\n---\nB\n',
                    b'---\nstatus:\n---\nB\n'):
            with self.subTest(raw=raw):
                self.doc(raw=raw)
                self.run_cli('check', str(self.file), ok=False)
                self.assertEqual(self.file.read_bytes(), raw)

    def test_reopen_equal_version_reports_no_regression(self):
        self.doc(version='0.3.1')
        r = self.run_cli('reopen', str(self.file), '--previous-version', '0.3.1')
        self.assertFalse(r['version_regression'])


if __name__ == '__main__':
    unittest.main()
