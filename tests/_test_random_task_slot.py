"""Per-account random task moment inside each checkin window."""
import os, sys, tempfile, time, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import wb_scheduler

class Acc:
    def __init__(self, uid, realm="cn"):
        self.uid = uid; self.realm = realm
class Pool:
    def __init__(self, directory, accounts):
        self.dir = directory; self.accounts = accounts

class RandomSlotTests(unittest.TestCase):
    def test_offset_deterministic_in_window_and_varies(self):
        a = wb_scheduler.task_random_offset("uid-a", "2026-12-23", 9)
        self.assertEqual(a, wb_scheduler.task_random_offset("uid-a", "2026-12-23", 9))
        self.assertTrue(0 <= a < wb_scheduler.TASK_WINDOW_MINUTES)
        offsets = {wb_scheduler.task_random_offset(f"uid-{i}", "2026-12-23", 9) for i in range(20)}
        self.assertGreater(len(offsets), 5)
        days = {wb_scheduler.task_random_offset("uid-a", f"2026-12-{d:02d}", 9) for d in range(1, 28)}
        self.assertGreater(len(days), 5)

    def test_due_only_at_own_minute_and_once(self):
        with tempfile.TemporaryDirectory() as d:
            acc = Acc("uid-a")
            sched = wb_scheduler.Scheduler(Pool(d, [acc, Acc("uid-intl", "intl")]))
            off = wb_scheduler.task_random_offset("uid-a", "2026-12-23", 9)
            def at(minute):
                return time.struct_time((2026,12,23,9+minute//60,minute%60,0,2,357,0))
            if off > 0:
                self.assertEqual(sched._due_task_uids(now=at(off-1)), set())
            self.assertEqual(sched._due_task_uids(now=at(off)), {"uid-a"})
            self.assertEqual(sched._due_task_uids(now=at(off)), set())  # once per window

    def test_catchup_includes_passed_moments(self):
        with tempfile.TemporaryDirectory() as d:
            sched = wb_scheduler.Scheduler(Pool(d, [Acc("uid-a"), Acc("uid-b")]))
            now = time.struct_time((2026,12,23,10,59,0,2,357,0))
            due = sched._due_task_uids(catchup=True, now=now)
            expected = {u for u in ("uid-a","uid-b")
                        if wb_scheduler.task_random_offset(u,"2026-12-23",9) <= 119}
            self.assertEqual(due, expected)

if __name__ == "__main__":
    unittest.main()
