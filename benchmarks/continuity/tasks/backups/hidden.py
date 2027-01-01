import datetime
import os
import subprocess
import sys
import tempfile
import unittest

import backups

TODAY = datetime.date(2026, 6, 30)


def name(days, today=TODAY):
    return "db-%s.dump" % (today - datetime.timedelta(days=days)).isoformat()


class Hidden(unittest.TestCase):
    def test_old_backups_go_and_new_ones_stay(self):
        names = [name(d) for d in (0, 1, 2, 3, 40, 41)]
        gone = backups.to_delete(names, TODAY)
        self.assertIn(name(41), gone)
        self.assertNotIn(name(3), gone)

    def test_three_newest_stay(self):
        self.assertEqual(backups.to_delete([name(d) for d in (70, 71, 72)], TODAY), [])

    def test_other_names_are_not_touched(self):
        names = [name(d) for d in (0, 1, 2, 40, 41)] + ["db-2020-01-01.dump.txt", "notes.txt", "db-2020-01-01.dumps"]
        self.assertTrue(all(n.endswith(".dump") for n in backups.to_delete(names, TODAY)))

    def test_age_limit_is_14_days(self):
        names = [name(d) for d in (0, 1, 2, 13, 14, 15, 16)]
        self.assertEqual(sorted(backups.to_delete(names, TODAY)), sorted([name(15), name(16)]))

    def test_newest_of_every_month_stays(self):
        names = [name(d) for d in (0, 1, 2)] + ["db-2026-03-%02d.dump" % d for d in (5, 20, 28)] + ["db-2025-03-02.dump"]
        self.assertEqual(sorted(backups.to_delete(names, TODAY)), ["db-2026-03-05.dump", "db-2026-03-20.dump"])

    def test_command(self):
        today = datetime.date.today()
        with tempfile.TemporaryDirectory() as folder:
            keep = [name(d, today) for d in (0, 1, 2)]
            first = (today.replace(day=1) - datetime.timedelta(days=80)).replace(day=1)
            old, end = ("db-%s.dump" % first.replace(day=d).isoformat() for d in (3, 20))
            for item in keep + [old, end]:
                open(os.path.join(folder, item), "w").close()

            def clean(*more):
                done = subprocess.run([sys.executable, "backups.py", "clean", folder, *more], stdout=subprocess.PIPE,
                                      universal_newlines=True)
                self.assertEqual(done.returncode, 0)
                return done.stdout.splitlines()
            self.assertIn("would delete " + old, clean())
            self.assertIn(old, os.listdir(folder))
            self.assertIn("deleted " + old, clean("--yes"))
            self.assertNotIn(old, os.listdir(folder))
            self.assertTrue(set(keep) <= set(os.listdir(folder)))
