from pathlib import Path
import tempfile
import unittest

from release import archive, filenames, sha, verify, version
from publish import publish


class FakeGitHub:
    repo = "test/repo"
    commit = "a" * 40

    def __init__(self):
        self.item = None
        self.latest = None
        self.stop = False
        self.corrupt = False
        self.previous = []

    def releases(self):
        return self.previous + ([self.item] if self.item else [])

    def call(self, path, method="GET", data=None, media=None):
        if path.startswith("/commits/refs/tags/"):
            return {"sha": self.commit}
        if path == "/releases" and method == "POST":
            self.item = dict(data, assets=[], id=1, html_url="mock")
        elif path.startswith("/uploads/releases/1/assets?name="):
            if self.stop and self.item["assets"]:
                raise ConnectionError("interrupted")
            self.item["assets"].append(dict(name=path.split("=")[1], size=len(data),
                                            state="uploaded", digest="sha256:" + sha(data)))
            if self.corrupt:
                self.item["assets"][-1]["digest"] = "broken"
        elif path == "/releases/1" and method == "PATCH":
            self.latest = data["make_latest"]
            self.item.update(data)
        elif path != "/releases/1" or method != "GET":
            raise AssertionError(path)
        return self.item


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.api = FakeGitHub()
        self.prepare("v1.2.3")

    def prepare(self, tag):
        self.tag = tag
        self.out = self.folder / tag
        self.out.mkdir()
        name, sidecar = filenames(tag)
        self.raw = archive(tag)
        (self.out / name).write_bytes(self.raw)
        self.sumfile = self.out / sidecar
        self.sumfile.write_bytes(f"{sha(self.raw)}  {name}\n".encode())

    def run_publish(self, dry_run=False):
        publish(self.api, self.tag, "a" * 40, self.out, dry_run)

    def test_strict_tags(self):
        for tag in ["v01.0.0", "1.2.3", "v1.2", "v1.0.0-x", "v1.0.0/../a"]:
            with self.assertRaises(ValueError):
                version(tag)

    def test_reproducible_and_corrupt(self):
        self.assertEqual(self.raw, archive(self.tag))
        self.sumfile.write_bytes(b"bad")
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            verify(self.tag, self.out, smoke=False)

    def test_dry_run(self):
        self.run_publish(True)
        self.assertIsNone(self.api.item)

    def test_interrupted_upload_resume_and_replay(self):
        self.api.stop = True
        with self.assertRaises(ConnectionError):
            self.run_publish()
        self.assertTrue(self.api.item["draft"])
        self.api.stop = False
        self.run_publish()
        self.assertFalse(self.api.item["draft"])
        self.assertEqual(self.api.latest, "true")
        self.run_publish()
        self.assertEqual(len(self.api.item["assets"]), 2)

    def test_prerelease_not_latest(self):
        self.prepare("v2.0.0-rc.1")
        self.run_publish()
        self.assertTrue(self.api.item["prerelease"])
        self.assertEqual(self.api.latest, "false")

    def test_older_not_latest(self):
        self.api.previous = [dict(tag_name="v1.10.0", draft=False, prerelease=False)]
        self.run_publish()
        self.assertEqual(self.api.latest, "false")

    def test_bad_upload_stays_draft(self):
        self.api.corrupt = True
        with self.assertRaisesRegex(ValueError, "damaged"):
            self.run_publish()
        self.assertTrue(self.api.item["draft"])

    def test_existing_release_untouched(self):
        self.api.item = dict(tag_name=self.tag, draft=False, body="manual release")
        with self.assertRaisesRegex(ValueError, "unrelated"):
            self.run_publish()
        self.assertEqual(self.api.item["body"], "manual release")

    def test_moved_tag(self):
        self.api.commit = "b" * 40
        with self.assertRaisesRegex(ValueError, "Tag changed"):
            self.run_publish()
        self.assertIsNone(self.api.item)
