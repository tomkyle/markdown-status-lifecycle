"""Behaviour tests for scripts/status_lifecycle.py.

Run from the skill directory: python3 -m unittest discover -s tests -v.
"""
import contextlib
import importlib.util
import io
import json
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
            ('check',),
            ('prepare', '--change-kind', 'substantive'),
            ('changed', '--previous-version', '0.1.0', '--change-kind', 'formal'),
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

    def test_formal_patch_does_not_revoke_approval(self):
        content = self.doc(version='0.3.2')
        r = self.run_cli('changed', str(self.file), '--previous-version', '0.3.1', '--change-kind', 'formal')
        self.assertEqual(r['new_status'], 'approved')
        self.assertFalse(r['status_changed'])
        self.assertEqual(self.file.read_bytes(), content)

    def test_substantive_patch_revokes_approval(self):
        content = self.doc(version='0.3.2')
        r = self.run_cli('changed', str(self.file), '--previous-version', '0.3.1', '--change-kind', 'substantive')
        self.assertEqual(r['new_status'], 'draft')
        self.assertTrue(r['status_changed'])
        self.assertEqual(self.file.read_bytes(), content.replace(b'status: "approved"', b'status: "draft"'))

    def test_substantive_minor_resets_ready(self):
        self.doc(status='ready',version='0.4.0')
        r = self.run_cli('changed', str(self.file), '--previous-version', '0.3.1', '--change-kind', 'substantive')
        self.assertTrue(r['status_changed'])
        self.assertEqual(r['new_status'], 'draft')

    def test_formal_minor_preserves_approval(self):
        self.doc(version='0.4.0')
        r = self.run_cli('changed', str(self.file), '--previous-version', '0.3.1', '--change-kind', 'formal')
        self.assertEqual(r['new_status'], 'approved')

    def test_prepare_acts_before_version_change(self):
        self.doc()
        r = self.run_cli('prepare', str(self.file), '--change-kind', 'substantive')
        self.assertEqual(r['version'], '0.3.1')
        self.assertEqual(r['new_status'], 'draft')
        self.assertIn(b'version: "0.3.1"', self.file.read_bytes())

    def test_formal_prepare_noop(self):
        content = self.doc()
        r = self.run_cli('prepare', str(self.file), '--change-kind', 'formal')
        self.assertFalse(r['status_changed'])
        self.assertEqual(self.file.read_bytes(), content)

    def test_substantive_draft_noop(self):
        content = self.doc(status='draft',version='0.3.2')
        r = self.run_cli('changed', str(self.file), '--previous-version', '0.3.1', '--change-kind', 'substantive')
        self.assertFalse(r['status_changed'])
        self.assertEqual(self.file.read_bytes(), content)

    def test_equal_versions_substantive_still_reopens(self):
        content = self.doc()
        r = self.run_cli('changed', str(self.file), '--previous-version', '0.3.1', '--change-kind', 'substantive')
        self.assertEqual(r['new_status'], 'draft')
        self.assertTrue(r['status_changed'])
        self.assertIn('version 0.3.1 -> 0.3.1', r['reason'])
        self.assertEqual(self.file.read_bytes(), content.replace(b'status: "approved"', b'status: "draft"'))

    def test_older_version_rejected(self):
        self.doc(version='0.3.1')
        self.run_cli('changed', str(self.file), '--previous-version', '0.4.0', '--change-kind', 'substantive', ok=False)
        self.assertIn(b'approved', self.file.read_bytes())

    def test_ready_requires_evidence(self):
        self.doc(status='draft')
        self.run_cli('ready', str(self.file), '--criteria-verified', ok=False)
        self.run_cli('ready', str(self.file), '--evidence', 'Evidence A', ok=False)
        self.assertIn(b'status: "draft"', self.file.read_bytes())
        r = self.run_cli('ready', str(self.file), '--criteria-verified', '--evidence', 'Evidence A')
        self.assertEqual(r['new_status'], 'ready')

    def test_approve_requires_human(self):
        self.doc(status='ready')
        self.run_cli('approve', str(self.file), ok=False)
        r = self.run_cli('approve', str(self.file), '--human-approved')
        self.assertEqual(r['new_status'], 'approved')

    def test_no_direct_approve_from_draft(self):
        self.doc(status='draft')
        self.run_cli('approve', str(self.file), '--human-approved', ok=False)

    def test_no_direct_ready_from_approved(self):
        self.doc(status='approved')
        self.run_cli('ready', str(self.file), '--criteria-verified', '--evidence', 'Evidence A', ok=False)


    def test_check_works_without_version(self):
        content = b'---\nstatus: draft\n---\nbody\n'
        self.doc(raw=content)
        r = self.run_cli('check', str(self.file))
        self.assertEqual(r['old_status'], 'draft')
        self.assertIsNone(r['version'])
        self.assertEqual(self.file.read_bytes(), content)

    def test_prepare_works_without_version(self):
        content = b'---\nstatus: approved\n---\nbody\n'
        self.doc(raw=content)
        r = self.run_cli('prepare', str(self.file), '--change-kind', 'substantive')
        self.assertEqual(r['new_status'], 'draft')
        self.assertEqual(self.file.read_bytes(), content.replace(b'approved', b'draft'))

    def test_ready_and_approve_work_without_version(self):
        self.doc(raw=b'---\nstatus: draft\n---\n')
        r = self.run_cli('ready', str(self.file), '--criteria-verified', '--evidence', 'Review')
        self.assertEqual(r['new_status'], 'ready')
        r = self.run_cli('approve', str(self.file), '--human-approved')
        self.assertEqual(r['new_status'], 'approved')

    def test_changed_without_version_applies_change_kind(self):
        content = b'---\nstatus: approved\n---\nbody\n'
        self.doc(raw=content)
        r = self.run_cli('changed', str(self.file), '--change-kind', 'substantive')
        self.assertEqual(r['new_status'], 'draft')
        self.assertTrue(r['status_changed'])
        self.assertIsNone(r['previous_version'])
        self.assertIn('(after editing)', r['reason'])
        self.assertEqual(self.file.read_bytes(), content.replace(b'approved', b'draft'))

    def test_other_metadata_cannot_block_status_operations(self):
        content = b'---\nversion: [invalid, yaml]\nstatus: approved\n---\n'
        self.doc(raw=content)
        r = self.run_cli('check', str(self.file))
        self.assertEqual(r['old_status'], 'approved')
        r = self.run_cli('prepare', str(self.file), '--change-kind', 'substantive')
        self.assertEqual(r['new_status'], 'draft')
        self.assertEqual(self.file.read_bytes(), content.replace(b'approved', b'draft'))
        r = self.run_cli('changed', str(self.file), '--previous-version', '0.1.0', '--change-kind', 'formal')
        self.assertIn('not comparable', r['reason'])
        self.assertEqual(r['old_status'], 'draft')

    def test_duplicate_version_does_not_block_changed(self):
        content = b'---\nversion: 1.0.0\nversion: 2.0.0\nstatus: approved\n---\n'
        self.doc(raw=content)
        self.assertEqual(self.run_cli('check', str(self.file))['old_status'], 'approved')
        r = self.run_cli('changed', str(self.file), '--previous-version', '1.0.0', '--change-kind', 'substantive')
        self.assertEqual(r['new_status'], 'draft')
        self.assertIn('not comparable', r['reason'])
        self.assertEqual(self.file.read_bytes(), content.replace(b'approved', b'draft'))

    def test_non_semver_version_does_not_block_changed(self):
        content = b'---\nversion: internal\nstatus: approved\n---\n'
        self.doc(raw=content)
        self.assertEqual(self.run_cli('check', str(self.file))['old_status'], 'approved')
        r = self.run_cli('changed', str(self.file), '--previous-version', '0.1.0', '--change-kind', 'formal')
        self.assertIn('not comparable', r['reason'])
        self.assertEqual(r['new_status'], 'approved')
        self.assertEqual(self.file.read_bytes(), content)

    def test_missing_version_does_not_prevent_prepare(self):
        content = b'---\nstatus: approved\n---\nbody\n'
        self.doc(raw=content)
        r = self.run_cli('prepare', str(self.file), '--change-kind', 'substantive')
        self.assertEqual(r['new_status'], 'draft')
        self.assertEqual(self.file.read_bytes(), content.replace(b'approved', b'draft'))

    def test_missing_status_skipped_without_touching(self):
        content = b'---\nversion: 0.3.1\n---\nbody\n'
        self.doc(raw=content)
        r = self.run_cli('changed', str(self.file), '--previous-version', '0.3.0', '--change-kind', 'substantive')
        self.assertEqual(r['result'], 'skipped')
        self.assertEqual(self.file.read_bytes(), content)

    def test_no_frontmatter_skipped_without_touching(self):
        content = self.doc(raw=b'# Hello\n')
        r = self.run_cli('prepare', str(self.file), '--change-kind', 'substantive')
        self.assertEqual(r['result'], 'skipped')
        self.assertEqual(self.file.read_bytes(), content)

    def test_invalid_status_rejected(self):
        self.doc(status='accepted')
        self.run_cli('check', str(self.file), ok=False)

    def test_duplicate_status_rejected(self):
        self.doc(raw=b'---\nversion: 0.3.1\nstatus: approved\nstatus: ready\n---\n')
        self.run_cli('prepare', str(self.file), '--change-kind', 'substantive', ok=False)

    def test_dry_run_is_not_status_changed(self):
        content = self.doc()
        r = self.run_cli('prepare', str(self.file), '--change-kind', 'substantive', '--dry-run')
        self.assertTrue(r['would_change'])
        self.assertFalse(r['status_changed'])
        self.assertEqual(self.file.read_bytes(), content)

    def test_crlf_bom_and_quotes_preserved(self):
        content = b'\xef\xbb\xbf---\r\nversion: 0.3.1\r\nstatus: \'approved\' # ok\r\n---\r\nHello\r\n'
        self.doc(raw=content)
        self.run_cli('prepare', str(self.file), '--change-kind', 'substantive')
        self.assertEqual(self.file.read_bytes(), content.replace(b"status: 'approved'", b"status: 'draft'"))

    def test_status_expectation_conflict(self):
        content = self.doc()
        self.run_cli('prepare', str(self.file), '--change-kind', 'substantive', '--expect-status', 'draft', ok=False)
        self.assertEqual(self.file.read_bytes(), content)

    def test_check_reports_done(self):
        self.doc(raw=b'---\nversion: 0.3.1\nstatus: done\n---\nbody\n')
        r = self.run_cli('check', str(self.file))
        self.assertEqual(r['old_status'], 'done')
        self.assertEqual(r['new_status'], 'done')
        self.assertFalse(r['status_changed'])

    def test_done_from_ready_or_approved_with_human_release(self):
        for status in ('ready', 'approved'):
            with self.subTest(status=status):
                self.doc(status=status)
                r = self.run_cli('done', str(self.file), '--human-approved')
                self.assertEqual(r['new_status'], 'done')
                self.assertTrue(r['status_changed'])
                self.assertIn(b'status: "done"', self.file.read_bytes())

    def test_done_requires_human(self):
        self.doc(status='ready')
        self.run_cli('done', str(self.file), ok=False)
        self.assertIn(b'status: "ready"', self.file.read_bytes())
        r = self.run_cli('done', str(self.file), '--human-approved')
        self.assertEqual(r['new_status'], 'done')

    def test_no_done_from_draft_or_done(self):
        self.doc(status='draft')
        self.run_cli('done', str(self.file), '--human-approved', ok=False)
        self.assertIn(b'status: "draft"', self.file.read_bytes())
        self.doc(status='done')
        self.run_cli('done', str(self.file), '--human-approved', ok=False)
        self.assertIn(b'status: "done"', self.file.read_bytes())

    def test_substantive_prepare_reopens_done(self):
        self.doc(status='done')
        r = self.run_cli('prepare', str(self.file), '--change-kind', 'substantive')
        self.assertEqual(r['new_status'], 'draft')
        self.assertTrue(r['status_changed'])
        self.assertIn(b'status: "draft"', self.file.read_bytes())

    def test_formal_prepare_keeps_done(self):
        content = self.doc(status='done')
        r = self.run_cli('prepare', str(self.file), '--change-kind', 'formal')
        self.assertEqual(r['new_status'], 'done')
        self.assertFalse(r['status_changed'])
        self.assertEqual(self.file.read_bytes(), content)

    def test_substantive_version_change_reopens_done(self):
        self.doc(status='done', version='0.3.2')
        r = self.run_cli('changed', str(self.file), '--previous-version', '0.3.1', '--change-kind', 'substantive')
        self.assertEqual(r['new_status'], 'draft')
        self.assertTrue(r['status_changed'])

    def test_no_ready_or_approve_from_done(self):
        self.doc(status='done')
        self.run_cli('ready', str(self.file), '--criteria-verified', '--evidence', 'Evidence', ok=False)
        self.run_cli('approve', str(self.file), '--human-approved', ok=False)
        self.assertIn(b'status: "done"', self.file.read_bytes())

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
        r = self.run_cli('prepare', str(self.file), '--change-kind', 'substantive')
        self.assertEqual(r['new_status'], 'draft')
        self.assertEqual(self.file.read_bytes(), content.replace(b'approved', b'draft'))

    def test_unicode_line_separator_in_status_rejected_without_touching(self):
        content = '---\nstatus: approved\u2028---\nBody\n'.encode('utf-8')
        self.doc(raw=content)
        self.run_cli('prepare', str(self.file), '--change-kind', 'substantive', ok=False)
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

    def test_ready_via_human_approval_flags(self):
        self.doc(status='draft')
        r = self.run_cli('ready', str(self.file), '--human-approved')
        self.assertEqual(r['new_status'], 'ready')
        self.assertEqual(r['reason'], 'External explicit human instruction confirmed')
        self.assertIn(b'status: "ready"', self.file.read_bytes())

    def test_ready_paths_incomplete_rejected(self):
        self.doc(status='draft')
        self.run_cli('ready', str(self.file), '--evidence', 'Evidence', ok=False)
        self.assertIn(b'status: "draft"', self.file.read_bytes())

    def test_ready_both_paths_prefer_criteria_reason(self):
        self.doc(status='draft')
        r = self.run_cli('ready', str(self.file), '--criteria-verified', '--evidence', 'Evidence', '--human-approved')
        self.assertEqual(r['reason'], 'External complete criteria verification confirmed')

    def test_no_ready_via_instruction_from_approved_or_done(self):
        self.doc(status='approved')
        self.run_cli('ready', str(self.file), '--human-approved', ok=False)
        self.doc(status='done')
        self.run_cli('ready', str(self.file), '--human-approved', ok=False)
        self.assertIn(b'status: "done"', self.file.read_bytes())

    def test_changed_invalid_previous_version_rejected(self):
        content = self.doc()
        self.run_cli('changed', str(self.file), '--previous-version', '0.3', '--change-kind', 'substantive', ok=False)
        self.assertEqual(self.file.read_bytes(), content)

    def test_changed_reason_reports_version_transition(self):
        self.doc(version='0.3.2')
        r = self.run_cli('changed', str(self.file), '--previous-version', '0.3.1', '--change-kind', 'formal')
        self.assertIn('version 0.3.1 -> 0.3.2', r['reason'])
        self.assertEqual(r['previous_version'], '0.3.1')


if __name__ == '__main__':
    unittest.main()
