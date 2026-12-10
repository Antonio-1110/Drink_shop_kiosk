from django.urls import path
from . import machine, views

urlpatterns = [
    path('inventory/shop/<int:shop>/ingredient/<int:ingredient>/', views.inventory, name='update-inventory'),
    # the drink machine's edge service (kiosk key)
    path('machine/heartbeat/', machine.heartbeat, name='machine-heartbeat'),
    path('machine/temperatures/', machine.temperatures, name='machine-temperatures'),
    path('machine/next-order/', machine.next_order, name='machine-next-order'),
    path('machine/lockers/', machine.lockers_to_open, name='machine-lockers'),
    path('machine/lockers/unlocks/<uuid:unlock_id>/', machine.unlock_result, name='machine-unlock-result'),
    path('machine/lockers/<int:number>/', machine.locker_door, name='machine-locker-door'),
]
