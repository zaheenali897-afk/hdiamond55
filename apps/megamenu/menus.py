"""Loads the mega menus for the website header (three small queries per page, whatever the number of items)."""
import logging

from django.db import ProgrammingError
from django.db.models import Prefetch

from .models import MegaMenu, MegaMenuColumn, MegaMenuItem

logger = logging.getLogger(__name__)


def attach_mega_menus(links):
    """Give every header link its visible columns: link.mega = [column, …] with column.links = [item, …]."""
    for link in links:
        link.mega = []
    if not links:
        return
    items = MegaMenuItem.objects.filter(is_active=True).select_related(*MegaMenuItem.RELATED)
    columns = MegaMenuColumn.objects.filter(is_active=True).prefetch_related(Prefetch("items", items, to_attr="links"))
    menus = MegaMenu.objects.filter(is_active=True, nav_link__in=[link.pk for link in links]).prefetch_related(
        Prefetch("columns", columns, to_attr="shown"))
    try:
        found = {menu.nav_link_id: menu.shown for menu in menus}
    except ProgrammingError:  # the new tables don't exist yet (migrations not applied): the plain menu still works
        logger.exception("Mega menu tables are missing: run `python manage.py migrate_safely`")
        return
    for link in links:
        link.mega = found.get(link.pk, [])
