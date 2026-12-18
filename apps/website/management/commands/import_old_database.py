"""
Bring all data from an OLD database into a NEW, empty project folder — the safe way to upgrade when the old
database was changed by a different version of the project (Django then reports "Conflicting migrations").

    python manage.py import_old_database D:\\hdiamond-backup\\db.sqlite3

How it works (the old database file is only READ, never changed):
  1. Creates this folder's database with the ORIGINAL V2 structure.
  2. Copies every table of that original structure from the old database: users/customers (with their
     passwords), products, photos, categories, orders, payments, reviews, appointments, wishlists, coupons,
     journal, settings, homepage texts, pages, menus, FAQs ...
  3. Upgrades it with this version's migrations (exactly like a normal upgrade: approved reviews stay approved).
  4. Also copies values of columns that exist in both the old and the new database (e.g. billing address
     fields added by the other version), where they are valid.
  Tables that only the other version had are NOT copied; they are listed at the end (they stay in your old file).
"""
from pathlib import Path

from django.apps import apps as global_apps
from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import DEFAULT_DB_ALIAS, connections
from django.db.migrations.executor import MigrationExecutor
from django.utils import timezone

# The migrations of the original V2 project — the structure every V2 database had before any upgrade.
BASELINE = [
    ("customers", "0001_initial"), ("products", "0002_review"), ("orders", "0001_initial"),
    ("website", "0003_sitesettings_show_coupon_field"), ("appointments", "0001_initial"),
    ("blog", "0001_initial"), ("wishlist", "0001_initial"),
]
CONTRIB = ["contenttypes", "auth", "admin", "sessions"]
# Rebuilt by Django itself (ids differ between databases) or not worth keeping.
SKIP_TABLES = {"django_migrations", "django_content_type", "auth_permission", "django_session",
               "django_admin_log", "sqlite_sequence"}
PERMISSION_LINK_TABLES = {"auth_user_user_permissions", "auth_group_permissions"}
# Not copied in step 4: options of "variable" products from the other version are not carried over,
# so those products are kept as normal (simple) products instead of being hidden from the shop.
SKIP_EXTRA_COLUMNS = {("products_product", "product_type")}


def q(name):
    return '"' + name.replace('"', '""') + '"'


class Command(BaseCommand):
    help = "Import all data from an old database file into this (new, empty) project's database."

    def add_arguments(self, parser):
        parser.add_argument("old_database", help="Path to the OLD db.sqlite3 (e.g. your backup copy).")

    # ------------------------------------------------------------------ helpers
    def tables(self, cursor, schema):
        cursor.execute(f"SELECT name FROM {schema}.sqlite_master WHERE type = 'table'")
        return {row[0] for row in cursor.fetchall()}

    def columns(self, cursor, schema, table):
        cursor.execute(f"PRAGMA {schema}.table_info({q(table)})")
        # (cid, name, type, notnull, dflt_value, pk)
        return {row[1]: row for row in cursor.fetchall()}

    def count(self, cursor, schema, table):
        cursor.execute(f"SELECT COUNT(*) FROM {schema}.{q(table)}")
        return cursor.fetchone()[0]

    # ------------------------------------------------------------------ main
    def handle(self, *args, old_database, **opts):
        connection = connections[DEFAULT_DB_ALIAS]
        if connection.vendor != "sqlite":
            raise CommandError("This import works with SQLite databases (db.sqlite3) only.")
        target = Path(connection.settings_dict["NAME"]).resolve()
        source = Path(old_database).expanduser().resolve()
        if not source.is_file():
            raise CommandError(f"Old database not found: {source}")
        if source == target:
            raise CommandError("That is this folder's own database. Give the path of your OLD database "
                               "(for example your backup copy D:\\hdiamond-backup\\db.sqlite3).")
        if connection.introspection.table_names():
            raise CommandError(
                f"This folder already has a database with tables ({target}).\n"
                "The import must start from an empty database. If this is a NEW folder and that file is not your "
                "real data, delete it (or rename it) and run the command again. Never delete your old/backup database.")

        cursor = connection.cursor()
        cursor.execute("ATTACH DATABASE %s AS old", [source.as_uri() + "?mode=ro"])
        old_tables = self.tables(cursor, "old")
        if not {"products_product", "orders_order", "auth_user"} <= old_tables:
            cursor.execute("DETACH DATABASE old")
            raise CommandError(f"{source} does not look like an H Diamond Jewellery database.")
        cursor.execute("DETACH DATABASE old")

        try:
            self.run_import(connection, source, target, old_tables)
        except Exception as exc:
            # Never leave a half-built database behind: move it aside (renamed, not deleted) so the import can be re-run.
            connection.close()
            stamp = timezone.localtime().strftime("%Y%m%d-%H%M%S")
            failed = target.with_name(f"{target.name}.failed-{stamp}")
            if target.exists():
                target.rename(failed)
            raise CommandError(f"The import stopped: {exc}\nYour old database was not changed. The unfinished new database "
                               f"was moved to {failed.name} - you can delete it. Fix the problem and run the command again.")

    def run_import(self, connection, source, target, old_tables):
        # 1) Original V2 structure.
        self.stdout.write("1/4  Creating the database with the original structure...")
        for app in CONTRIB:
            call_command("migrate", app, verbosity=0, interactive=False)
        for app, name in BASELINE:
            call_command("migrate", app, name, verbosity=0, interactive=False)

        executor = MigrationExecutor(connection)
        state = executor.loader.project_state(list(executor.loader.applied_migrations), at_end=True)
        models_by_table = {m._meta.db_table: m for m in state.apps.get_models(include_auto_created=True)}

        # 2) Copy every table of the original structure.
        self.stdout.write("2/4  Copying your data...")
        cursor = connection.cursor()
        cursor.execute("ATTACH DATABASE %s AS old", [source.as_uri() + "?mode=ro"])
        baseline_tables = sorted(self.tables(cursor, "main") - SKIP_TABLES)
        baseline_columns = {t: self.columns(cursor, "main", t) for t in baseline_tables}
        copied, missing = {}, []
        with connection.constraint_checks_disabled():
            for table in baseline_tables:
                if table not in old_tables:
                    missing.append(table)
                    continue
                if table in PERMISSION_LINK_TABLES:
                    copied[table] = self.copy_permission_links(cursor, table)
                    continue
                copied[table] = self.copy_table(cursor, table, baseline_columns[table], models_by_table.get(table))
        cursor.execute("DETACH DATABASE old")
        connection.check_constraints()

        # 3) Upgrade to this version (runs this version's own data conversions).
        self.stdout.write("3/4  Upgrading to this version...")
        call_command("migrate", verbosity=0, interactive=False)

        # 4) Values of columns that exist in both the old and the new structure.
        self.stdout.write("4/4  Copying extra fields that both versions have...")
        cursor = connection.cursor()
        cursor.execute("ATTACH DATABASE %s AS old", [source.as_uri() + "?mode=ro"])
        extra = self.copy_extra_columns(cursor, copied, baseline_columns)
        variable_before = 0
        if "product_type" in self.columns(cursor, "old", "products_product"):
            cursor.execute("SELECT COUNT(*) FROM old.products_product WHERE product_type = 'variable'")
            variable_before = cursor.fetchone()[0]
        not_copied = sorted((t, self.count(cursor, "old", t)) for t in old_tables
                            if t not in copied and t not in SKIP_TABLES and not t.startswith("sqlite_"))
        cursor.execute("DETACH DATABASE old")

        self.report(copied, missing, extra, not_copied, variable_before, target)

    # ------------------------------------------------------------------ copying
    def copy_table(self, cursor, table, new_cols, model):
        old_cols = self.columns(cursor, "old", table)
        insert_cols, select_exprs, params = [], [], []
        fields = {f.column: f for f in model._meta.concrete_fields} if model else {}
        for name, (_, _, _, notnull, default, pk) in new_cols.items():
            if name in old_cols:
                insert_cols.append(q(name))
                select_exprs.append(q(name))
            elif table == "products_review" and name == "is_approved" and "status" in old_cols:
                # The other version replaced is_approved with a status column.
                insert_cols.append(q(name))
                select_exprs.append("CASE WHEN \"status\" = 'approved' THEN 1 ELSE 0 END")
            elif notnull and default is None and not pk:
                field = fields.get(name)
                if field is None or not field.has_default():
                    raise CommandError(f"Cannot copy {table}: the old database has no column '{name}'.")
                insert_cols.append(q(name))
                select_exprs.append("%s")
                params.append(field.get_db_prep_save(field.get_default(), connections[DEFAULT_DB_ALIAS]))
        cursor.execute(f"INSERT INTO main.{q(table)} ({', '.join(insert_cols)}) "
                       f"SELECT {', '.join(select_exprs)} FROM old.{q(table)}", params)
        return self.count(cursor, "main", table)

    def copy_permission_links(self, cursor, table):
        """Permission ids differ between databases: match them by app, model and codename."""
        owner = "user_id" if table == "auth_user_user_permissions" else "group_id"
        cursor.execute(f"""
            INSERT INTO main.{q(table)} ({owner}, permission_id)
            SELECT link.{owner}, np.id
            FROM old.{q(table)} link
            JOIN old.auth_permission op ON op.id = link.permission_id
            JOIN old.django_content_type oct ON oct.id = op.content_type_id
            JOIN main.django_content_type nct ON nct.app_label = oct.app_label AND nct.model = oct.model
            JOIN main.auth_permission np ON np.content_type_id = nct.id AND np.codename = op.codename""")
        return self.count(cursor, "main", table)

    def copy_extra_columns(self, cursor, copied, baseline_columns):
        model_fields = {}
        for model in global_apps.get_models():
            for field in model._meta.concrete_fields:
                model_fields[(model._meta.db_table, field.column)] = field
        done = []
        for table in copied:
            new_cols = self.columns(cursor, "main", table)
            old_cols = self.columns(cursor, "old", table)
            if "id" not in new_cols or "id" not in old_cols:
                continue
            for name in new_cols:
                if name in baseline_columns[table] or name not in old_cols or (table, name) in SKIP_EXTRA_COLUMNS:
                    continue
                field = model_fields.get((table, name))
                if field is None or field.is_relation:
                    continue  # links to the other version's tables can't be carried over
                condition = f"o.{q(name)} IS NOT NULL"
                params = []
                if field.choices:
                    values = [str(value) for value, _ in field.flatchoices]
                    condition += f" AND CAST(o.{q(name)} AS TEXT) IN ({', '.join(['%s'] * len(values))})"
                    params = values
                cursor.execute(
                    f"UPDATE main.{q(table)} SET {q(name)} = (SELECT o.{q(name)} FROM old.{q(table)} o "
                    f"WHERE o.id = main.{q(table)}.id) "
                    f"WHERE id IN (SELECT o.id FROM old.{q(table)} o WHERE {condition})", params)
                if cursor.rowcount:
                    done.append(f"{table}.{name} ({cursor.rowcount})")
        return done

    # ------------------------------------------------------------------ report
    def report(self, copied, missing, extra, not_copied, variable_before, target):
        from django.contrib.auth import get_user_model
        from apps.orders.models import Order
        from apps.products.models import Product, Review
        User = get_user_model()
        self.stdout.write(self.style.SUCCESS(f"\nDone. Your data is now in {target}"))
        self.stdout.write(
            f"  Accounts: {User.objects.count()} (admins: {User.objects.filter(is_superuser=True).count()})   "
            f"Products: {Product.objects.count()}   Orders: {Order.objects.count()}   "
            f"Reviews: {Review.objects.count()} ({Review.objects.filter(status='approved').count()} approved)")
        if extra:
            self.stdout.write("  Also copied from the other version: " + ", ".join(extra))
        if missing:
            self.stdout.write(self.style.WARNING("  Not in the old database (left empty): " + ", ".join(missing)))
        if variable_before:
            self.stdout.write(self.style.WARNING(
                f"  {variable_before} product(s) had options (variations) in the other version. Those options use a "
                "different structure and were not copied, so these products are now normal products. To sell them "
                "with options again: Dashboard > Attributes, then open the product and add its variations."))
        with_rows = [f"{t} ({n})" for t, n in not_copied if n]
        if with_rows:
            self.stdout.write(self.style.WARNING(
                "  These tables only existed in the other version and were NOT copied (they stay in your old file):\n    "
                + ", ".join(with_rows)))
        self.stdout.write("\nNext: start the site as usual (START-WINDOWS.bat). Log in with your existing admin account.")
