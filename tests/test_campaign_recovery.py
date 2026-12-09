import io
import json
import unittest
from argparse import Namespace
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from tools.commands.campaign_run import campaign_status, run_campaign


class CampaignRecovery(unittest.TestCase):
    def test_failed_source_keeps_diagnostic_and_other_sources_continue(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            args = Namespace(profile="profile", run_id="demo", source=["bad", "ok"], count=2)
            profile = {"_file_path": "profile", "rules": []}
            success = {"status": "completed", "ready": 1}
            failure = RuntimeError("FFmpeg failed\nError initializing filters")
            with patch("tools.commands.campaign_run._run_root", return_value=root), \
                 patch("tools.commands.campaign_run.load_campaign_profile", return_value=profile), \
                 patch("tools.commands.campaign_run._advance") as advance:
                advance.side_effect = [failure, success]
                with redirect_stdout(io.StringIO()), self.assertRaises(SystemExit):
                    run_campaign(args)
                output = io.StringIO()
                with redirect_stdout(output):
                    campaign_status(args)
                snapshot = json.loads(output.getvalue())
                self.assertEqual(snapshot["ready"], 1)
                self.assertEqual(snapshot["sources"][0]["details"][-1], "Error initializing filters")
                args.source = None
                args.count = None
                advance.side_effect = [success, success]
                output = io.StringIO()
                with redirect_stdout(output):
                    run_campaign(args)
                self.assertEqual(json.loads(output.getvalue())["status"], "completed")
