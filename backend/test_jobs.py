import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app import config, jobs


class ResumeTests(unittest.TestCase):
    def test_resume_queues_only_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with patch.multiple(config, DB=root / "jobs.db", JOBS=root), patch("threading.Thread.start"):
                manager = jobs.Mgr(None)
                jid = manager.store.create("scan.pdf")["id"]
                self.assertFalse(manager.resume(jid))
                manager.store.update(jid, status="failed", error="timeout", finished="yesterday")
                self.assertTrue(manager.resume(jid))
                self.assertFalse(manager.resume(jid))
                self.assertEqual(manager._q, [(jid, True)])
                job = manager.store.get(jid)
                self.assertEqual(job["status"], "queued")
                self.assertIsNone(job["error"])
                self.assertIsNone(job["finished"])
                self.assertFalse(manager.resume("missing"))
