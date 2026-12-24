import io
import json
import unittest
from argparse import Namespace
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from tools.commands.campaign_run import run_campaign


class CampaignRun(unittest.TestCase):
    def test_resume_reuses_saved_sources_and_counts_only_ready_clips(self):
        with TemporaryDirectory() as temporary:
            profile = {"_file_path": str(Path(temporary) / "campaign.json")}
            args = Namespace(run_id="launch", profile="campaign", source=["video.mp4"], count=2)
            with patch("tools.commands.campaign_run.Path", wraps=Path) as path:
                path.side_effect = lambda *parts: Path(temporary, *parts[1:]) if parts[0] == "output" else Path(*parts)
                with patch("tools.commands.campaign_run.load_campaign_profile", return_value=profile):
                    with patch("tools.commands.campaign_run._advance") as advance:
                        for asked in ("curation_requested", "review_requested"):
                            advance.return_value = {"status": asked, "plan": "plan.json"}
                            output = io.StringIO()
                            with redirect_stdout(output):
                                run_campaign(args)
                            self.assertEqual(json.loads(output.getvalue())["status"], "awaiting_decisions")

                        args.source = None
                        args.count = None
                        advance.return_value = {"status": "completed", "ready": 1, "expected": 1}
                        output = io.StringIO()
                        with redirect_stdout(output), self.assertRaises(SystemExit) as result:
                            run_campaign(args)
                        self.assertEqual(result.exception.code, 2)
                        self.assertEqual(json.loads(output.getvalue())["ready"], 1)

                        exports = [str(Path(temporary) / f"clip_{i}.mp4") for i in (1, 2)]
                        advance.return_value = {"status": "qa_failed", "ready": 1, "exports": exports[:1]}
                        output = io.StringIO()
                        with redirect_stdout(output), self.assertRaises(SystemExit) as result:
                            run_campaign(args)
                        self.assertEqual(result.exception.code, 1)
                        report = json.loads(output.getvalue())
                        self.assertEqual(report["status"], "failed")
                        self.assertEqual(report["exports"], exports[:1])

                        advance.return_value = {"status": "completed", "ready": 2, "expected": 2, "exports": exports}
                        output = io.StringIO()
                        with redirect_stdout(output):
                            run_campaign(args)
                        report = json.loads(output.getvalue())
                        self.assertEqual(report["status"], "completed")
                        self.assertEqual(report["exports"], exports)
