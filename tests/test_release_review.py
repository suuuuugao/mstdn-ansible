"""Exercise the opt-in publisher with a fake GitHub API and no network."""
import contextlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import release_review as review
sys.path.pop(0)


class ReleaseReview(unittest.TestCase):
    def setUp(self):
        self.missing = {"v5.0.999": True}
        self.items = []
        self.rows = json.loads((review.ROOT / review.LEDGER).read_text())["mastodon_releases"]
        self.rows["v5.0.999"] = self.rows["v5.0.4"].copy()
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.cache = Path(self.temp.name)
        self.git = self.mock('git', side_effect=lambda *args: 'base' if args[0] == "rev-parse" else '')
        self.detect = self.mock('missing_releases', return_value=self.missing)
        self.mock('catalog', return_value=self.rows.items())
        self.api = self.mock('api', side_effect=self.request)
        self.publish = self.mock('publish')

    def mock(self, name, **kwargs):
        context = patch.object(review, name, **kwargs)
        self.addCleanup(context.stop)
        return context.start()

    def request(self, path, payload=None, pages=False):
        if path == "commits/main":
            return {"sha": "base"}
        if path == "issues?state=all&per_page=100":
            self.assertTrue(pages)
            return list(self.items)
        self.assertIn(path, ["issues", "pulls"])
        self.assertIn("https://github.com/mastodon/mastodon/releases/tag/", payload["body"])
        row = dict(title=payload["title"], body=payload["body"], state="closed")
        if path == "pulls":
            self.assertTrue(payload["draft"])
            self.assertEqual(payload["base"], "main")
            row["pull_request"] = {}
        self.items.append(row)
        return {"html_url": "https://example.test/1"}

    def run_review(self, *args):
        with contextlib.redirect_stdout(io.StringIO()):
            review.review(self.cache, *args)

    def test_no_activity_in_preview_or_when_current(self):
        self.run_review()
        self.detect.return_value = {}
        self.run_review(True, True)
        self.api.assert_not_called()
        self.publish.assert_not_called()

    def test_issue_and_draft_are_idempotent_even_after_close(self):
        self.run_review(True, True)
        self.run_review(True, True)
        self.assertEqual(len(self.items), 2)
        self.publish.assert_called_once()
        branch, files, base = self.publish.call_args.args
        self.assertEqual(base, "base")
        self.assertRegex(branch, r"^feature/catalog-[a-f0-9]{16}$")
        self.assertEqual(set(files), {review.LEDGER, "docs/releases.md", "CHANGELOG.md"})
        for text in files.values():
            self.assertIn("v5.0.999", text)
        self.assertEqual(json.loads(files[review.LEDGER])["mastodon_releases"], self.rows)

    def test_reject_incomplete_or_modified_release_data_before_writes(self):
        self.rows["v5.0.999"]["ruby"] = "unknown"
        with self.assertRaises(ValueError):
            self.run_review(True, True)
        del self.rows["v5.0.999"]
        with self.assertRaises(ValueError):
            self.run_review(True, True)
        self.assertEqual(self.items, [])
        self.publish.assert_not_called()

    def test_errors_stop_before_mutating(self):
        self.detect.side_effect = OSError
        with self.assertRaises(OSError):
            self.run_review(True, True)
        self.api.assert_not_called()
        self.detect.side_effect = None
        self.api.side_effect = PermissionError
        with self.assertRaises(PermissionError):
            self.run_review(True, True)
        self.publish.assert_not_called()

    def test_an_open_pr_blocks_overlapping_draft_but_not_new_issue(self):
        self.run_review(True, True)
        self.items[-1].update(state="open", number=12)
        self.missing["v5.0.1000"] = False
        self.run_review(True, True)
        self.assertEqual(len(self.items), 3)
        self.assertIn("v5.0.1000", self.items[-1]["title"])
        self.publish.assert_called_once()

    def test_one_issue_per_version(self):
        self.run_review(True, False)
        self.missing["v5.1.0"] = False
        self.run_review(True, False)
        self.assertEqual(len(self.items), 2)
        self.publish.assert_not_called()


class Identity(unittest.TestCase):
    def test_reject_another_account_before_repository_calls(self):
        with patch.dict(os.environ, GH_TOKEN="unused", GH_HOST="example.test", GITHUB_TOKEN="unused"):
            with patch.object(review.subprocess, "check_output", return_value="another-account\n") as call:
                with self.assertRaises(RuntimeError):
                    review.api("issues", {"title": "test"})
                call.assert_called_once()
                env = call.call_args.kwargs["env"]
                self.assertFalse({"GH_TOKEN", "GH_HOST", "GITHUB_TOKEN"} & env.keys())
                self.assertEqual(env["GH_REPO"], review.REPO)

    def test_wrong_push_target(self):
        with patch.object(review, "git", side_effect=[review.ORIGIN, "other"]), \
                patch.object(review.subprocess, "run") as ssh:
            with self.assertRaises(RuntimeError):
                review.check_ssh()
            ssh.assert_not_called()


    def test_divergent_branch_is_not_replaced(self):
        def fake_git(*args, **kw):
            if args[0:2] == ("worktree", "add"):
                directory = Path(args[-2])
                directory.mkdir()
                (directory / "CHANGELOG.md").write_text("original")
            self.assertNotIn(args[0], ("push", "commit"))
            return {"write-tree": "draft", "rev-parse": "main", "ls-remote": "sha ref"}.get(args[0], "")

        previous = {"parents": [{"sha": "older-base"}], "commit": {"tree": {"sha": "draft"}}}
        with patch.object(review, "git", side_effect=fake_git), patch.object(review, "check_ssh"), \
                patch.object(review, "api", return_value=previous):
            with self.assertRaisesRegex(RuntimeError, "feature/catalog-demo"):
                review.publish("feature/catalog-demo", {"CHANGELOG.md": "proposal"}, "base")
