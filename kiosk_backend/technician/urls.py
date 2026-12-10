from django.contrib import admin
from django.urls import path

from . import views

# every page needs a signed-in staff member (the admin's login page, with its lockout)
staff = admin.site.admin_view

urlpatterns = [
    path('', staff(views.home), name='tech-home'),
    path('orders/', staff(views.orders), name='tech-orders'),
    path('orders/<int:pk>/', staff(views.order), name='tech-order'),
    path('orders/<int:pk>/act/', staff(views.order_act), name='tech-order-act'),
    path('shops/<int:pk>/', staff(views.shop), name='tech-shop'),
    path('shops/<int:pk>/act/', staff(views.shop_act), name='tech-shop-act'),
    path('stock/', staff(views.stock), name='tech-stock'),
    path('stock/act/', staff(views.stock_act), name='tech-stock-act'),
    path('menu/', staff(views.menu), name='tech-menu'),
    path('menu/act/', staff(views.menu_act), name='tech-menu-act'),
    path('log/', staff(views.logbook), name='tech-log'),
    path('log/act/', staff(views.log_act), name='tech-log-act'),
    path('lang/<str:code>/', staff(views.set_language), name='tech-lang'),
]
