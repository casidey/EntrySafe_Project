import shutil
import tempfile
from io import StringIO
from pathlib import Path
from unittest import mock

from django.conf import settings
from django.core.files.storage import InMemoryStorage
from django.core.management import CommandError, call_command
from django.test import SimpleTestCase, override_settings


class StorageSettingsTests(SimpleTestCase):
    def test_tests_never_use_the_supabase_bucket(self):
        self.assertEqual(settings.SUPABASE_S3_BUCKET, "")
        self.assertEqual(
            settings.STORAGES["default"]["BACKEND"], "django.core.files.storage.FileSystemStorage"
        )


class PushMediaCommandTests(SimpleTestCase):
    def setUp(self):
        self.media = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.media, ignore_errors=True)
        (self.media / "id_proofs" / "2026" / "11").mkdir(parents=True)
        (self.media / "id_proofs" / "2026" / "11" / "id.jpg").write_bytes(b"id")
        (self.media / "restricted" / "persons").mkdir(parents=True)
        (self.media / "restricted" / "persons" / "p.png").write_bytes(b"photo")
        (self.media / ".DS_Store").write_bytes(b"x")
        self.bucket = InMemoryStorage()
        patcher = mock.patch("apps.home.management.commands.push_media.default_storage", self.bucket)
        patcher.start()
        self.addCleanup(patcher.stop)

    def run_cmd(self, *args):
        out = StringIO()
        call_command("push_media", *args, stdout=out)
        return out.getvalue()

    @override_settings(SUPABASE_S3_BUCKET="")
    def test_refuses_when_no_bucket_is_configured(self):
        with self.assertRaises(CommandError):
            self.run_cmd()

    def test_copies_files_keeping_their_names_and_skips_existing(self):
        with override_settings(SUPABASE_S3_BUCKET="entrysafe-media", MEDIA_ROOT=self.media):
            out = self.run_cmd()
            self.assertIn("copied 2 file(s)", out)
            self.assertTrue(self.bucket.exists("id_proofs/2026/11/id.jpg"))
            self.assertTrue(self.bucket.exists("restricted/persons/p.png"))
            self.assertFalse(self.bucket.exists(".DS_Store"))
            with self.bucket.open("restricted/persons/p.png", "rb") as fh:
                self.assertEqual(fh.read(), b"photo")
            again = self.run_cmd()
            self.assertIn("copied 0 file(s); 2 already in bucket", again)

    def test_dry_run_copies_nothing(self):
        with override_settings(SUPABASE_S3_BUCKET="entrysafe-media", MEDIA_ROOT=self.media):
            out = self.run_cmd("--dry-run")
        self.assertIn("would copy 2 file(s)", out)
        self.assertFalse(self.bucket.exists("id_proofs/2026/11/id.jpg"))

    def test_check_writes_reads_and_deletes_a_test_file(self):
        with override_settings(SUPABASE_S3_BUCKET="entrysafe-media"):
            out = self.run_cmd("--check")
        self.assertIn("Connected", out)
        self.assertEqual(self.bucket.listdir("")[1], [])
