from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.auth.admin import GroupAdmin, UserAdmin
from django.contrib.auth.models import Group

from apps.dashboard.owner import current_owner, is_owner

from .models import Address

admin.site.register(Address, list_display=("full_name", "user", "city", "postcode", "is_default"))

User = get_user_model()
admin.site.unregister(User)
admin.site.unregister(Group)


@admin.register(User)
class SafeUserAdmin(UserAdmin):
    """Django's user pages, without a way around Dashboard › Owner email settings:
    nobody makes a second full admin here, and staff can't touch the owner or another staff account (or their own: that
    is Dashboard › Password), nor give themselves more rights."""

    def get_readonly_fields(self, request, obj=None):
        fields = list(super().get_readonly_fields(request, obj))
        owner = current_owner()
        if owner or not request.user.is_superuser:
            fields.append("is_superuser")
        if not request.user.is_superuser:
            fields += ["is_staff", "groups", "user_permissions"]
        if owner and obj and obj.pk == owner.user_id:
            fields += ["username", "email", "is_active", "is_staff"]
        return list(dict.fromkeys(fields))

    def has_change_permission(self, request, obj=None):
        """Also guards the “change password” page."""
        if obj and (obj.is_staff or obj.is_superuser) and not request.user.is_superuser:
            return False
        owner = current_owner() if obj else None
        if owner and obj.pk == owner.user_id and not is_owner(request.user, owner):
            return False
        return super().has_change_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        owner = current_owner() if obj else None
        if obj and ((obj.is_staff or obj.is_superuser) and not request.user.is_superuser or owner and obj.pk == owner.user_id):
            return False
        return super().has_delete_permission(request, obj)


@admin.register(Group)
class OwnerGroupAdmin(GroupAdmin):
    """A group hands out permissions, so only a full admin may see or change one."""

    def has_module_permission(self, request):
        return request.user.is_superuser

    def has_view_permission(self, request, obj=None):
        return request.user.is_superuser

    has_add_permission = has_module_permission
    has_change_permission = has_delete_permission = has_view_permission
