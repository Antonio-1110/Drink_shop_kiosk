from django.contrib import admin

from .models import Entry


@admin.register(Entry)
class EntryAdmin(admin.ModelAdmin):
    """The logbook is written from the technician app (/tech/) and never edited, so it stays a record."""
    list_display = ('at', 'kind', 'shop', 'order', 'author_name', 'text', 'resolved_at')
    list_filter = ('kind', 'shop', ('resolved_at', admin.EmptyFieldListFilter))
    search_fields = ('text', 'author_name', 'order__id')
    readonly_fields = [f.name for f in Entry._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
