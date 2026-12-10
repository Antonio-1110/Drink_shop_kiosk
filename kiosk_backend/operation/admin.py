from django.contrib import admin
from . import lockers
from .models import (Alert, Drink, DrinkIngredient, Shop, Ingredient, Inventory, Kiosk, Locker, LockerUnlock, StockMovement,
                     TemperatureReading, DesignerConfig)

# Register your models here.

# 1. Register the Drink Model
@admin.register(Drink)
class DrinkAdmin(admin.ModelAdmin):
    # Optional: Customize the list view for easier auditing
    list_display = ('name', 'l_price', 's_price', 'get_category_display') 
    list_editable = ('l_price', 's_price') # Allow quick price updates

@admin.register(Shop)
class ShopAdmin(admin.ModelAdmin):
    list_display = ('id', 'name', 'address', 'get_shop_type_display')
    
@admin.register(Ingredient)
class IngredientAdmin(admin.ModelAdmin):
    list_display = ('id', 'code', 'name', 'kind', 'unit_of_measure', 'offered_in_designer', 'designer_price')
    list_filter = ('kind', 'offered_in_designer')

@admin.register(DrinkIngredient)
class DrinkIngredientAdmin(admin.ModelAdmin):
    list_display = ('drink', 'ingredient', 'required_quantity')
    list_editable = ('required_quantity',)
    list_filter = ('drink',)

@admin.register(Inventory)
class InventoryAdmin(admin.ModelAdmin):
    list_display = ('id', 'shop', 'ingredient', 'current_stock')
    list_editable = ('current_stock',)
    list_filter = ('shop',)

    def save_model(self, request, obj, form, change):
        # a stock edit here is a stock count: log it as a movement like every other stock change,
        # measured against the stock right now (orders may have used some since the page opened)
        if not (change and 'current_stock' in form.changed_data):
            return super().save_model(request, obj, form, change)
        counted = obj.current_stock
        others = [name for name in form.changed_data if name != 'current_stock']
        if others:
            obj.save(update_fields=others)
        obj.refresh_from_db(fields=['current_stock'])
        if counted != obj.current_stock:
            obj.adjust_stock(counted - obj.current_stock, StockMovement.Reason.ADJUSTMENT,
                             note="Counted in the admin.", user=request.user)

@admin.register(Kiosk)
class KioskAdmin(admin.ModelAdmin):
    list_display = ('machine_id', 'shop', 'operational_status', 'sfa_locked', 'consecutive_failures', 'last_heartbeat')
    list_filter = ('operational_status', 'sfa_locked')
    actions = ['resume_selling']

    @admin.action(description="Machine checked: resume selling after failed drinks")
    def resume_selling(self, request, queryset):
        count = queryset.exclude(consecutive_failures=0).update(consecutive_failures=0)
        self.message_user(request, f"{count} machine(s) can take orders again.")


@admin.register(Alert)
class AlertAdmin(admin.ModelAdmin):
    # raised and cleared by the background jobs (operation/alerts.py); fix the cause and it clears itself
    list_display = ('opened_at', 'shop', 'kind', 'message', 'resolved_at')
    list_filter = (('resolved_at', admin.EmptyFieldListFilter), 'kind', 'shop')
    readonly_fields = ('kind', 'shop', 'message', 'opened_at', 'resolved_at', 'notified_at')

    def has_add_permission(self, request):
        return False


@admin.register(StockMovement)
class StockMovementAdmin(admin.ModelAdmin):
    list_display = ('created_at', 'inventory', 'change', 'stock_after', 'reason', 'order', 'created_by')
    list_filter = ('reason', 'inventory__shop')

@admin.register(TemperatureReading)
class TemperatureReadingAdmin(admin.ModelAdmin):
    list_display = ('recorded_at', 'inventory', 'temp_c', 'within_bounds')
    list_filter = ('within_bounds', 'inventory__shop')


@admin.register(DesignerConfig)
class DesignerConfigAdmin(admin.ModelAdmin):
    def has_add_permission(self, request):
        return not DesignerConfig.objects.exists()


@admin.register(Locker)
class LockerAdmin(admin.ModelAdmin):
    """Pickup lockers. Opening a door here doesn't mark the order collected: it's for checking or
    emptying a compartment. Orders change status only through their own history."""
    list_display = ('shop', 'number', 'state', 'order', 'loaded_at', 'door_open', 'note')
    list_filter = ('shop', 'state')
    readonly_fields = ('order', 'loaded_at', 'door_open')
    actions = ['open_door', 'mark_empty', 'out_of_service', 'back_in_service']

    @admin.action(description="Open the door (to check or empty it)")
    def open_door(self, request, queryset):
        for locker in queryset:
            lockers.staff_open(locker, request.user.get_username())
        self.message_user(request, f"Asked the machine to open {queryset.count()} locker door(s).")

    @admin.action(description="Emptied: free the locker for the next order")
    def mark_empty(self, request, queryset):
        count = queryset.exclude(state=Locker.State.OUT_OF_SERVICE).update(
            state=Locker.State.FREE, order=None, loaded_at=None)
        self.message_user(request, f"{count} locker(s) free.")

    @admin.action(description="Take out of service")
    def out_of_service(self, request, queryset):
        count = queryset.update(state=Locker.State.OUT_OF_SERVICE,
                                note=f"Taken out of service by {request.user.get_username()}"[:200])
        self.message_user(request, f"{count} locker(s) out of service.")

    @admin.action(description="Fixed: back in service")
    def back_in_service(self, request, queryset):
        # a locker that still lists an order keeps it until it's emptied
        held = queryset.filter(state=Locker.State.OUT_OF_SERVICE).exclude(order=None).update(
            state=Locker.State.HOLDING, note='')
        free = queryset.filter(state=Locker.State.OUT_OF_SERVICE, order=None).update(state=Locker.State.FREE, note='')
        self.message_user(request, f"{held + free} locker(s) back in service.")


@admin.register(LockerUnlock)
class LockerUnlockAdmin(admin.ModelAdmin):
    """Every request to open a locker door and what the machine said: the locker's history."""
    list_display = ('requested_at', 'locker', 'order', 'requested_by', 'status', 'done_at', 'reason')
    list_filter = ('status', 'locker__shop')
    readonly_fields = [f.name for f in LockerUnlock._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
