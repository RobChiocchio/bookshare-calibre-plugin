"""Run with calibre-debug -e tests/offline_startup.py from the repository root."""

import importlib.util
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.error import URLError

spec = importlib.util.spec_from_file_location("bookshare_test_plugin", Path("calibre-plugin/__init__.py").resolve())
plugin = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = plugin
spec.loader.exec_module(plugin)


class OfflineStartupTest(unittest.TestCase):
    def setUp(self):
        self.store = plugin.BookshareStore(None, "Bookshare")
        self.browser = Mock()
        self.browser.open.side_effect = URLError("offline")
        self.store.create_browser = Mock(return_value=self.browser)

    def test_startup_does_not_require_a_connection(self):
        self.store.do_genesis()
        self.browser.open.assert_not_called()
        self.assertFalse(self.store.logged_in)

    def test_saving_settings_before_search_does_not_log_in_twice(self):
        self.store.do_genesis()
        widget = Mock()
        with patch.object(self.store, "login") as login, patch.object(plugin.bookshare, "search_bookshare", return_value=[]):
            self.store.save_settings(widget)
            widget.save_settings.assert_called_once_with()
            login.assert_called_once_with()
            list(self.store.search("example"))
            login.assert_called_once_with()

    def test_guest_search_does_not_repeat_the_login_check(self):
        self.store.do_genesis()
        with patch.object(self.store, "login", return_value=False) as login, patch.object(plugin.bookshare, "search_bookshare", return_value=[]):
            list(self.store.search("example"))
            list(self.store.search("again"))
            login.assert_called_once_with()

    def test_search_retries_after_an_offline_attempt_and_reuses_the_session(self):
        self.store.do_genesis()
        with patch.object(plugin.bookshare, "search_bookshare", return_value=["book"]) as search:
            with self.assertRaises(URLError):
                list(self.store.search("example"))
            search.assert_not_called()

            self.browser.open.side_effect = None
            self.browser.response.return_value.read.return_value = b"Log out"
            self.assertEqual(list(self.store.search("example", 3, 10)), ["book"])
            search.assert_called_once_with("example", 3, 10, self.browser)
            self.assertTrue(self.store.logged_in)
            self.browser.open.reset_mock()
            self.assertEqual(list(self.store.search("again")), ["book"])
            self.browser.open.assert_not_called()


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(OfflineStartupTest)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful():
        sys.exit(1)
