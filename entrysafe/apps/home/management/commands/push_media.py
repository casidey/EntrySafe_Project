"""Copy uploads from the local media/ folder into the Supabase Storage bucket.

    python manage.py push_media --check    # test the connection to the bucket
    python manage.py push_media --dry-run  # list the files that would be copied
    python manage.py push_media            # copy files that are not in the bucket yet

Run it once after adding the SUPABASE_S3_* values to .env. Each file keeps its name
(for example id_proofs/2026/11/id.jpg), so the paths already saved in the database
keep working.
"""
from pathlib import Path

from django.conf import settings
from django.core.files.base import ContentFile, File
from django.core.files.storage import default_storage
from django.core.management.base import BaseCommand, CommandError

CHECK_NAME = "_entrysafe_connection_check.txt"


class Command(BaseCommand):
    help = "Copy files from the local media folder into the Supabase Storage bucket."

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true", help="List the files without copying them.")
        parser.add_argument("--check", action="store_true", help="Write, read and delete one small test file.")

    def handle(self, *args, **opts):
        if not settings.SUPABASE_S3_BUCKET:
            raise CommandError(
                "SUPABASE_S3_BUCKET is not set in .env, so uploads are still stored in the local media folder."
            )
        if opts["check"]:
            self._check()
            return

        root = Path(settings.MEDIA_ROOT)
        files = sorted(p for p in root.rglob("*") if p.is_file() and not p.name.startswith(".")) if root.is_dir() else []
        copied = skipped = 0
        for path in files:
            name = path.relative_to(root).as_posix()
            if default_storage.exists(name):
                skipped += 1
                continue
            if opts["dry_run"]:
                self.stdout.write(f"would copy  {name}")
            else:
                with path.open("rb") as fh:
                    default_storage.save(name, File(fh, name=path.name))
                self.stdout.write(f"copied      {name}")
            copied += 1

        verb = "would copy" if opts["dry_run"] else "copied"
        self.stdout.write(self.style.SUCCESS(
            f"{verb} {copied} file(s); {skipped} already in bucket '{settings.SUPABASE_S3_BUCKET}'."
        ))

    def _check(self):
        bucket = settings.SUPABASE_S3_BUCKET
        try:
            saved = default_storage.save(CHECK_NAME, ContentFile(b"EntrySafe storage check"))
            with default_storage.open(saved, "rb") as fh:
                ok = fh.read() == b"EntrySafe storage check"
            default_storage.delete(saved)
        except Exception as exc:  # show the real reason (wrong key, endpoint, bucket name...)
            raise CommandError(f"Could not use bucket '{bucket}': {exc}") from exc
        if not ok:
            raise CommandError(f"Bucket '{bucket}' returned different content than was written.")
        self.stdout.write(self.style.SUCCESS(f"Connected: wrote, read and deleted a test file in bucket '{bucket}'."))
