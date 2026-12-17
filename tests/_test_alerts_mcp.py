import unittest
import wb_alerts, wb_mcp

class TestAlerts(unittest.TestCase):
    def test_degradation_fires_once(self):
        sent = []
        orig = wb_alerts.send_alert
        wb_alerts.send_alert = sent.append
        try:
            t = wb_alerts.DegradationTracker()
            for i in range(30):
                t.record(9000, 200, now=1000 + i)
            self.assertEqual(len(sent), 1)
        finally:
            wb_alerts.send_alert = orig

    def test_mcp_list(self):
        out = wb_mcp.handle({"id": 1, "method": "tools/list"}, "http://x", "")
        names = [t["name"] for t in out["result"]["tools"]]
        self.assertIn("generate_video", names)

if __name__ == "__main__":
    unittest.main()
