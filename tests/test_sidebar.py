import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from codex_sidebar.sessions import Stats
from codex_sidebar.terminal import View
from codex_sidebar.ui import title_lines
from codex_sidebar.usage import AccountLimits


class SidebarTests(unittest.TestCase):
    def test_titles(self):
        self.assertEqual(title_lines('Short title', 20, 2), ['Short title'])
        lines = title_lines('Long title ' * 10, 20, 2)
        self.assertEqual(len(lines), 2)
        self.assertTrue(lines[-1].endswith('…'))

    def test_project_and_clicks(self):
        with tempfile.TemporaryDirectory() as d, patch('codex_sidebar.sessions.home', Path(d)):
            stats = Stats()
            db = sqlite3.connect(Path(d) / 'state_5.sqlite')
            db.execute('CREATE TABLE threads(id,updated_at,name,title,cwd,archived,source,attached_thread_parent_id)')
            for key, folder in [('current', stats.cwd), ('other', stats.cwd / 'nested')]:
                db.execute('INSERT INTO threads VALUES(?,?,?,?,?,?,?,?)',
                           (key, 10, 'Test title ' * 5, '', str(folder), 0, 'cli', None))
            db.commit()
            db.close()
            stats.update()
            for height in (19, 24, 40):
                self.assertEqual(stats.render(height).count('│'), height)
                self.assertEqual(list(stats.rows.values()), ['new', 'current', 'current'])

    def test_mouse(self):
        view = View()
        view.alt = True
        view.width = 32
        self.assertEqual(view.input(b'\033[<0;6;15M', None), b'')
        self.assertEqual(view.click, 15)
        self.assertEqual(view.input(b'\033[<0;42;5M', None), b'\033[<0;10;5M')

    def test_shared_quota(self):
        with patch.object(AccountLimits, 'load_cached_limits'):
            account = AccountLimits()
        account.accept({'rateLimits': {'primary': {'windowDurationMins': 300, 'usedPercent': 65}}})
        for old in (5, 99):
            stats = Stats()
            stats.consume({'payload': {'type': 'token_count', 'rate_limits': {
                'primary': {'window_minutes': 300, 'used_percent': old}}}})
            self.assertIn('65%', stats.render(30, account=account))
