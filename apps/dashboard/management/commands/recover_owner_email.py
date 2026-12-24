"""
Owner email recovery, for when both the password and the old mailbox are lost.

    python manage.py recover_owner_email new@address.com
    python manage.py recover_owner_email new@address.com --account <username>   (no owner recorded, or another account)

It needs the website's database and email settings, so nobody can run it from the website. The new address must still
be verified with a code. Afterwards the old password no longer works: choose a new one with “Forgot password”.
"""
import secrets

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

from apps.dashboard import owner


class Command(BaseCommand):
    help = "Move the owner account to a new, verified email address (needs server access)."

    def add_arguments(self, parser):
        parser.add_argument("email")
        parser.add_argument("--account", help="username of the superuser to use")

    def handle(self, *args, email, account=None, **options):
        record = owner.current_owner()
        superusers = get_user_model().objects.filter(is_superuser=True, is_staff=True, is_active=True)
        if account:
            user = superusers.filter(username=account).first()
        else:
            user = record.user if record else superusers.first() if superusers.count() == 1 else None
        if user is None or not superusers.filter(pk=user.pk).exists():
            raise CommandError("Name an active superuser with --account <username>.")
        try:
            change = owner.send_code(user, owner.clean_new_email(user, email))
            self.stdout.write(f"A code was sent to {change.new_email}.")
            while True:
                try:
                    owner.verify_code(user, input("Code: "))
                    break
                except owner.OwnerEmailError as error:
                    self.stdout.write(str(error))
                    if owner.pending_change(user) is None:
                        raise
            change = owner.complete_change(user, secrets.token_urlsafe(48))
        except owner.OwnerEmailError as error:
            raise CommandError(f"{error} Nothing was changed.") from None
        owner.notify_old_address(change)
        self.stdout.write(self.style.SUCCESS(
            f"{change.new_email} is now the owner email. Choose a password with “Forgot password” on the dashboard sign-in page."))
