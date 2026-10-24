import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from migrate_orders import migrate_orders


class IsolatedOrdersTestCase(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.db_path = Path(directory.name) / 'test.sqlite3'
        migrate_orders(self.db_path, backup=False)
        self.path_patch = patch('database.DEFAULT_DB_PATH', self.db_path)
        self.path_patch.start()
        self.addCleanup(self.path_patch.stop)
