"""One group per defect repaired in chantier 1."""
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from argparse import Namespace
from pathlib import Path
from unittest.mock import patch

from tools import manifest, shorty3, shorty3_jobs
from tools.commands import campaign_run
from tools.qa import audit_export_clip
from tools.shorty_sdk import LocalProject

ROOT = Path(__file__).resolve().parents[1]
HOLD_LOCK = """
import sys, time
from pathlib import Path
from tools import shorty3, shorty3_jobs
path = Path(sys.argv[1])
def wait(*args, **kwargs):
    path.with_name("ready").touch()
    time.sleep(60)
if sys.argv[2] == "project":
    shorty3.validate = wait
    shorty3.apply(path, {"revision": 0}, 0, "x")
else:
    shorty3_jobs.launch = wait
    shorty3.validate = lambda *a: ([], 1)
    shorty3_jobs.start(path, path.with_name("out.mp4"))
"""


class Folder(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)


class SourceDigests(Folder):
    """Changing a word must not read the whole source again."""

    def setUp(self):
        super().setUp()
        self.source = self.folder / "source.mp4"
        self.source.write_bytes(b"a" * (9 << 20))
        self.age(self.source)
        self.path = self.folder / "project.json"
        self.path.write_text(json.dumps({
            "schema": "shorty.project/v1", "revision": 0,
            "output": {"width": 1080, "height": 1920, "fps": 30},
            "media": [{"id": "source", "path": "source.mp4", "sha256": shorty3.sha256(self.source)}],
            "tracks": [{"items": [{"id": "t", "type": "text", "text": "a", "start": 0, "duration": 1}]}],
        }), encoding="utf-8")
        cache = patch.object(manifest, "DIGEST_CACHE_DIR", self.folder / "digests", create=True)
        cache.start()
        self.addCleanup(cache.stop)
        settle = patch.object(manifest, "DIGEST_SETTLE_NS", 0)
        settle.start()
        self.addCleanup(settle.stop)
        self.reads = []
        self.opened = open

        def spy(file, mode="r", *args, **kwargs):
            if "b" in mode and Path(str(file)).name == "source.mp4":
                self.reads.append(file)
            return self.opened(file, mode, *args, **kwargs)
        opener = patch("builtins.open", spy)
        opener.start()
        self.addCleanup(opener.stop)

    @staticmethod
    def age(path, seconds=60):
        moment = time.time_ns() - seconds * 10**9
        os.utime(path, ns=(moment, moment))

    def new_process(self):
        manifest._SOURCE_DIGEST_CACHE.clear()

    def test_word_edits_read_the_source_once_across_processes(self):
        local = LocalProject(self.path)
        for revision, text in enumerate(("b", "c", "d")):
            self.new_process()
            local.set_text("t", text, revision)
        self.assertEqual(len(self.reads), 1)

    def test_replaced_source_is_always_detected(self):
        local = LocalProject(self.path)
        local.set_text("t", "b", 0)
        stamp = self.source.stat()
        other = self.folder / "other.mp4"
        other.write_bytes(b"b" * (9 << 20))
        os.utime(other, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
        os.replace(other, self.source)  # Same name, size and date.
        for fresh in (False, True):
            if fresh:
                self.new_process()
            with self.assertRaisesRegex(ValueError, "Empreinte différente"):
                local.set_text("t", "c", 1)

    def test_source_rewritten_in_place_with_its_old_date_is_detected(self):
        before = manifest.get_cached_file_digest(self.source)
        stamp = self.source.stat()
        with self.opened(self.source, "r+b") as stream:
            stream.write(b"b")
        os.utime(self.source, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
        self.assertNotEqual(manifest.get_cached_file_digest(self.source), before)
        self.new_process()
        self.assertNotEqual(manifest.get_cached_file_digest(self.source), before)

    def test_recent_or_damaged_entries_are_not_trusted(self):
        with patch.object(manifest, "DIGEST_SETTLE_NS", 60 * 10**9):
            for _ in range(2):  # Its old modification date does not hide the recent write.
                manifest.get_cached_file_digest(self.source)
        self.assertEqual(len(self.reads), 2)
        self.new_process()
        expected = manifest.get_cached_file_digest(self.source)
        for entry in (self.folder / "digests").glob("*.json"):
            entry.write_text("{", encoding="utf-8")
        self.new_process()
        self.assertEqual(manifest.get_cached_file_digest(self.source), expected)


class ClipIdentity(unittest.TestCase):
    @staticmethod
    def identity(**options):
        return manifest.build_clip_identity("absent.mp4", 0, 5, "Titre", options)["identity_hash"]

    def test_sharpen_strength_changes_the_identity(self):
        self.assertNotEqual(self.identity(sharpen=0.3), self.identity(sharpen=1.5))
        self.assertNotEqual(self.identity(sharpen=1.0), self.identity(sharpen=True))
        self.assertEqual(self.identity(sharpen=0), self.identity(sharpen=False))

    def test_unknown_option_is_refused(self):
        with self.assertRaisesRegex(ValueError, "grain"):
            self.identity(grain=0.5)


class AbandonedLocks(Folder):
    def setUp(self):
        super().setUp()
        self.path = self.folder / "project.json"
        self.path.write_text(json.dumps({"schema": "shorty.project/v1", "revision": 0}), encoding="utf-8")

    def act(self, kind):
        if kind == "project":
            with patch.object(shorty3, "validate", return_value=([], 1)):
                return shorty3.apply(self.path, {"revision": 0}, 0, "x")
        with (patch.object(shorty3, "validate", return_value=([], 1)), patch.object(shorty3_jobs, "launch")):
            return shorty3_jobs.start(self.path, self.folder / "out.mp4")

    def check(self, kind, message):
        child = subprocess.Popen([sys.executable, "-B", "-c", HOLD_LOCK, str(self.path), kind], cwd=ROOT)
        try:
            for _ in range(300):
                if (self.folder / "ready").exists():
                    break
                time.sleep(0.05)
            self.assertTrue((self.folder / "ready").exists())
            with self.assertRaisesRegex(ValueError, message):
                self.act(kind)
        finally:
            child.kill()
            child.wait()
        # Windows may release the lock slightly after the process has ended.
        deadline = time.monotonic() + 5
        while True:
            try:
                return self.act(kind)
            except ValueError as error:
                if message not in str(error) or time.monotonic() > deadline:
                    raise
                time.sleep(0.05)

    def test_project_lock_is_respected_then_recovered(self):
        self.check("project", "Projet verrouillé")

    def test_job_lock_is_respected_then_recovered(self):
        self.assertEqual(self.check("job", "Tâche en cours de création")["state"], "interrupted")
        job = next((self.folder / ".shorty3-jobs").glob("*.json"))
        with patch.object(shorty3_jobs, "launch") as launch:
            shorty3_jobs.control("resume", job)
        launch.assert_called_once_with(job.resolve())

    def test_queued_job_follows_its_process(self):
        with patch.object(shorty3, "validate", return_value=([], 1)), patch.object(
                shorty3_jobs.subprocess, "Popen", return_value=Namespace(pid=os.getpid())):
            status = shorty3_jobs.start(self.path, self.folder / "out.mp4")
        self.assertEqual(status["state"], "queued")
        with patch.object(shorty3_jobs, "alive", return_value=False):
            self.assertEqual(shorty3_jobs.control("status", status["job"])["state"], "interrupted")


class ErrorCodes(Folder):
    """Resuming must depend on codes, not on the wording of messages."""

    def test_qa_reports_a_code_for_each_error(self):
        clip = self.folder / "a.mp4"
        clip.write_bytes(b"x")
        report = audit_export_clip(clip, {"mentions": ["@a"]}, caption="b")
        self.assertEqual(report["error_codes"], ["FILE_TOO_SMALL", "CAPTION_MENTION_MISSING"])
        self.assertEqual(len(report["errors"]), 2)
        self.assertEqual(audit_export_clip(self.folder / "b.mp4")["error_codes"], ["FILE_MISSING"])

    def advance(self, job, clips):
        folder = self.folder / "source_01"
        (folder / "curation").mkdir(parents=True, exist_ok=True)
        video = self.folder / "video.mp4"
        video.touch()
        job.update(source=str(video), video=str(video))
        (folder / "curation/request.json").write_text('{"source_sha256": "x"}', encoding="utf-8")
        (folder / "curation/plan.json").write_text(json.dumps({
            "status": "approved", "reviewer": {"role": "shortform-curator", "name": "t"}}), encoding="utf-8")
        batches = []

        def render(args):
            batches.append(args)
            return {"records": [{"file": name, "caption": ""} for name in clips], "render_errors": {}, "title": "t"}
        parser = Namespace(parse_args=lambda _: Namespace(func=render, mode="full", sub_template="simple"))
        plan = [{"start": 10.0 * i, "end": 10.0 * i + 5} for i in range(len(clips))]
        report = {"clips": [{"name": name, "passed": not codes, "errors": ["Reworded message"] * len(codes),
                             "error_codes": codes} for name, codes in clips.items()]}
        with (patch("tools.cli.build_parser", return_value=parser), patch("tools.cli.write_batch_publication"),
              patch("tools.manifest.get_cached_file_digest", return_value="x"),
              patch("tools.curation.autofix_curated_plan", return_value={"valid_after_fix": True}),
              patch("tools.curation.load_curated_plan", return_value=(plan, None)),
              patch.object(campaign_run, "audit_exports_folder", return_value=report)):
            job["result"] = campaign_run._advance(job, folder, {"_file_path": "p"}, 1, lambda: None)
        return batches[0]

    def test_reworded_messages_keep_the_same_recovery(self):
        job = {}
        clips = {"source_01_001.mp4": ["METADATA_UNREADABLE"], "source_01_002.mp4": ["DURATION_TOO_SHORT"],
                 "source_01_003.mp4": ["AUDIO_SILENT"], "source_01_004.mp4": ["PROBE_FAILED", "DURATION_INVALID"]}
        self.advance(job, clips)
        self.assertEqual(job["retry_exports"], ["source_01_001.mp4"])
        self.assertEqual([block["bounds"] for block in job["duration_blocks"]], [(10.0, 15.0), (30.0, 35.0)])
        job = json.loads(json.dumps(job))  # State reloaded from disk.
        batch = self.advance(job, clips)
        self.assertEqual(batch.retry_exports, {"source_01_001.mp4"})
        self.assertEqual(set(batch.duration_blocked), {2, 4})
        self.assertEqual(len(job["duration_blocks"]), 2)

    def test_batches_started_before_codes_still_resume(self):
        name = "source_01_001.mp4"
        job = {"result": {"qa_errors": {name: ["Échec du contrôle audio/vidéo FFmpeg : x"],
                                       "source_01_002.mp4": ["Durée trop courte (1.0s < min campagne 5.0s)."]}},
               "duration_blocks": [{"bounds": [10.0, 15.0], "errors": ["Durée trop courte (…)"]}]}
        batch = self.advance(job, {name: [], "source_01_002.mp4": []})
        self.assertEqual(batch.retry_exports, {name})
        self.assertEqual(set(batch.duration_blocked), {2})


class InstalledPackage(Folder):
    def test_command_starts_outside_the_repository(self):
        work = self.folder / "empty"
        work.mkdir()
        environment = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"} | {"PYTHONUTF8": "1"}
        subprocess.run([sys.executable, "-c", "from setuptools import setup; setup()", "-q", "egg_info",
                        "--egg-base", str(self.folder), "build", "--build-base", str(self.folder / "build"),
                        "--build-lib", str(self.folder / "lib")], cwd=ROOT, env=environment, check=True,
                       capture_output=True)
        code = ("import sys; sys.path.insert(0, sys.argv.pop(1)); from tools.shorty_entry import main; "
                "sys.argv = ['shorty', '--help']; sys.exit(main())")
        done = subprocess.run([sys.executable, "-B", "-I", "-c", code, str(self.folder / "lib")], cwd=work,
                              env=environment, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(done.returncode, 0, done.stderr[-1500:])
        self.assertIn("campaign", done.stdout)
