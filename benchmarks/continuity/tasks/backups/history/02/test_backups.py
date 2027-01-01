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

    def test_older_than_30_days(self):
        names = [name(d) for d in (1, 2, 3, 29, 30, 31, 45)]
        self.assertEqual(backups.to_delete(names, TODAY), [name(45), name(31)])

    def test_the_three_newest_stay(self):
        self.assertEqual(backups.to_delete([name(d) for d in (100, 200, 300)], TODAY), [])


if __name__ == "__main__":
    unittest.main()
