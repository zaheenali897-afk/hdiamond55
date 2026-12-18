"""`python manage.py bring_old_data`: copies an old folder's database + photos and upgrades it (tested with copies,
never this test run's own database)."""
import io
import shutil
import sqlite3
import tempfile
from pathlib import Path

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase, override_settings

from apps.website.management.commands.bring_old_data import Command


class BringOldDataTests(SimpleTestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.old, self.new = self.tmp / "projects" / "old-site", self.tmp / "projects" / "new-site"
        for folder in (self.old, self.new):
            folder.mkdir(parents=True)
            (folder / "manage.py").write_text("")
        sqlite3.connect(self.old / "db.sqlite3").execute("CREATE TABLE t (x)").connection.commit()

    def test_finds_the_old_folder_next_to_this_one(self):
        self.assertEqual(Command().find_old_folder(self.new.resolve()), [self.old.resolve()])

    def test_refuses_a_folder_without_a_database(self):
        empty = self.tmp / "empty"
        empty.mkdir()
        with override_settings(DATABASES={"default": {"ENGINE": "django.db.backends.sqlite3",
                                                      "NAME": str(self.new / "db.sqlite3")}}):
            with self.assertRaisesMessage(CommandError, "There is no db.sqlite3"):
                call_command("bring_old_data", str(empty), yes=True, stdout=io.StringIO())

    def test_auto_does_nothing_when_this_folder_already_has_data(self):
        sqlite3.connect(self.new / "db.sqlite3").execute("CREATE TABLE mine (x)").connection.commit()
        with override_settings(BASE_DIR=self.new, DATABASES={"default": {"ENGINE": "django.db.backends.sqlite3",
                                                                         "NAME": str(self.new / "db.sqlite3")}}):
            out = io.StringIO()
            call_command("bring_old_data", auto=True, stdout=out)
        self.assertEqual(out.getvalue(), "")
        tables = sqlite3.connect(self.new / "db.sqlite3").execute("SELECT name FROM sqlite_master").fetchall()
        self.assertEqual(tables, [("mine",)])
