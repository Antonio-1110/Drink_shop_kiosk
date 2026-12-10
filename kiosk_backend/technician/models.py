from django.conf import settings
from django.db import models


class Entry(models.Model):
    """One line in the shop's logbook, written by staff in the technician app: a customer-service
    note or complaint on an order, an incident, a cleaning, a fridge check, a visit, or a record of a
    change staff made (CHANGE, written by the app itself, with what changed in `details`).

    Entries are never edited or deleted, so they stay a true record; a mistake is corrected with a
    new entry. Complaints and incidents stay open until someone resolves them."""
    class Kind(models.TextChoices):
        NOTE = 'NOTE', 'Note'
        COMPLAINT = 'COMPLAINT', 'Customer complaint'
        INCIDENT = 'INCIDENT', 'Incident'
        CLEANING = 'CLEANING', 'Cleaning'
        TEMP_CHECK = 'TEMP_CHECK', 'Fridge temperature check'
        VISIT = 'VISIT', 'Shop visit'
        CHANGE = 'CHANGE', 'Change made by staff'

    OPENABLE = (Kind.COMPLAINT, Kind.INCIDENT)  # kinds that stay open until resolved

    kind = models.CharField(max_length=10, choices=Kind.choices)
    shop = models.ForeignKey('operation.Shop', on_delete=models.PROTECT, null=True, blank=True, related_name='log_entries')
    order = models.ForeignKey('ordering.Order', on_delete=models.PROTECT, null=True, blank=True,
                              related_name='log_entries')
    inventory = models.ForeignKey('operation.Inventory', on_delete=models.SET_NULL, null=True, blank=True,
                                  related_name='log_entries')
    text = models.CharField(max_length=1000)
    details = models.JSONField(default=dict, blank=True)  # e.g. {"s_price": ["3.50", "3.80"]}
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                               related_name='+')
    author_name = models.CharField(max_length=150)  # kept if the account is removed
    at = models.DateTimeField(auto_now_add=True, db_index=True)
    resolved_at = models.DateTimeField(null=True, blank=True)
    resolved_by = models.CharField(max_length=150, blank=True)
    resolution = models.CharField(max_length=500, blank=True)

    class Meta:
        ordering = ['-at', '-pk']
        verbose_name_plural = 'logbook entries'
        verbose_name = 'logbook entry'

    @property
    def is_open(self):
        return self.kind in self.OPENABLE and self.resolved_at is None

    def __str__(self):
        return f"{self.get_kind_display()} by {self.author_name}: {self.text[:60]}"
