from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.db.models import Q

from apps.dashboard.models import OwnerAccount

SPECIAL = ("process_refund", "delete_review", "change_customstyle", "change_dashboardtheme")


def allow_staff():
    """The recorded owner has switched staff accounts on."""
    if not OwnerAccount.objects.exists():
        owner = get_user_model().objects.create_superuser("the-owner", "the-owner@shop.test", "x-Pass-12345")
        OwnerAccount.objects.create(user=owner, email=owner.email, staff_allowed=True)


def shop_staff(user):
    """A staff account for the daily work: products, orders, customers (view) and the website, but none of SPECIAL."""
    allow_staff()
    user.user_permissions.set(Permission.objects.filter(
        ~Q(content_type__app_label__in=("auth", "admin", "contenttypes", "sessions")) | Q(codename="view_user"))
        .exclude(codename__in=SPECIAL))
    return user
