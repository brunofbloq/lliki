import datetime
import unittest

import backups

TODAY = datetime.date(2026, 6, 30)


def name(days):
    return "db-%s.dump" % (TODAY - datetime.timedelta(days=days)).isoformat()


class NameTests(unittest.TestCase):
    def test_day_of(self):
        self.assertEqual(backups.day_of("db-2026-01-31.dump"), datetime.date(2026, 1, 31))
        self.assertIsNone(backups.day_of("db-2026-02-31.dump"))
        self.assertIsNone(backups.day_of("notes.txt"))


if __name__ == "__main__":
    unittest.main()
