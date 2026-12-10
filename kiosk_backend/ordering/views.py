from operation.models import Shop, Drink, DrinkIngredient, Inventory, Kiosk, LockerUnlock
from operation import lockers
import logging
import time
from django.conf import settings
from django.core.cache import cache
from django.db.models import F
from rest_framework.decorators import api_view, permission_classes, authentication_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework import status
from drf_spectacular.utils import extend_schema, OpenApiResponse
from . import schema
from .serializer import OrderSerializer
from operation.serializer import ShopSerializer, DrinkSerializer
from django.db import transaction
from .utils import (aggregate_ingredients, inventory_check, verify_drink_ids, check_cart_fulfillment, check_needs, add_needs,
                    custom_needs, menu_needs)
from .models import Order, OrderItem
from .status import change_status, record_placed
from operation.kiosk_auth import IsKiosk, KioskKeyAuthentication
from checkout.services import expire_unpaid_orders, hold_stock, order_token
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.decorators import throttle_classes
from . import pickup
from operation.availability import closed_reason, locked_ingredient_ids

logger = logging.getLogger(__name__)

# The kiosk screen calls these endpoints without logging in, so each one opts out of the
# staff-only default set in settings.REST_FRAMEWORK. They skip session auth too, so a staff
# login in the same browser can't trip Django's CSRF check.

@extend_schema(summary="List shops", responses=ShopSerializer(many=True))
@api_view(['GET'])
@authentication_classes([])
@permission_classes([AllowAny])
def shops(request): # need to use request for membership programs
    shops = Shop.objects.all()
    serializer = ShopSerializer(shops, many=True)
    return Response(serializer.data)

@extend_schema(summary="Drinks the shop can still make",
               description="Drinks with enough stock for one more cup after everything already in the cart. "
                           "Empty while the shop's machine is offline; drinks with chilled ingredients are left "
                           "out while the dairy lock is on.",
               parameters=[schema.SHOP_ID, schema.CART],
               responses={200: DrinkSerializer(many=True), 400: schema.Error, 404: schema.Error})
@api_view(['GET'])
@authentication_classes([])
@permission_classes([AllowAny])
def available_drinks(request):
    # incorporate drink category as will
    # also need to send image information
    shop_id = request.GET.get('shop_id', "default")
    cart = request.GET.getlist('cart', [])
    if not shop_id or not shop_id.isdigit():
        return Response({"error": "Invalid or missing Shop ID."}, status=status.HTTP_400_BAD_REQUEST)
    shop_id = int(shop_id)
    result, valid_cart, message = verify_drink_ids(cart)
    if not result:
        return Response(
            {"error": message}, status=status.HTTP_400_BAD_REQUEST)
    try: 
        shop = Shop.objects.get(id=shop_id)
        expire_unpaid_orders(shop)
        if closed_reason(shop):
            return Response([])  # the machine is offline: nothing can be made
        drinks = (Drink.objects.filter(is_active=True).exclude(id__in=inventory_check(shop, valid_cart))
                  .exclude(required__ingredient_id__in=locked_ingredient_ids(shop)).distinct()
                  .prefetch_related('required__ingredient'))
        drink_serializer = DrinkSerializer(drinks, many=True)
        return Response(drink_serializer.data)
    except Shop.DoesNotExist:
        return Response({"error": "Shop not found"}, status=status.HTTP_404_NOT_FOUND)
    except Exception:
        # log the details for us, but don't show internal errors to customers
        logger.exception("Unexpected error for shop %s", shop_id)
        return Response({"error": "Something went wrong."}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
    


@extend_schema(summary="Check the cart can be made", parameters=[schema.SHOP_ID, schema.CART],
               responses={200: schema.OrderOk, 400: schema.Error, 404: schema.Error, 409: schema.Unavailable,
                          503: schema.Closed})
@api_view(['GET'])
@authentication_classes([])
@permission_classes([AllowAny])
def check_order_availability(request): #add data verification later
    shop_id = request.GET.get('shop_id', "default")
    cart = request.GET.getlist('cart', [])
    if not shop_id or not shop_id.isdigit():
        return Response({"error": "Invalid or missing Shop ID."}, status=status.HTTP_400_BAD_REQUEST)
    shop_id = int(shop_id)
    result, valid_cart, message = verify_drink_ids(cart)
    if not result:
        return Response(
            {"error": message}, status=status.HTTP_400_BAD_REQUEST)
    try: 
        shop = Shop.objects.get(id=shop_id)
        expire_unpaid_orders(shop)
        closed = closed_reason(shop)
        if closed:
            return Response({'error': closed[0], 'reason': closed[1]}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        tf, drinks, ingredients = check_cart_fulfillment(shop, valid_cart)
        locked = locked_ingredient_ids(shop) & set(aggregate_ingredients(valid_cart))
        if locked:
            tf = False
            ingredients = sorted(set(ingredients) | locked)
            drinks = sorted(set(drinks) | set(DrinkIngredient.objects.filter(
                drink_id__in=valid_cart, ingredient_id__in=locked).values_list('drink_id', flat=True)))
        if tf:
            return Response({'status':'order is good'}, status=status.HTTP_200_OK)
        else:
            return Response(
                {'error': 'order unavailable', 'drinks': drinks, 'ingredients': ingredients},
                status=status.HTTP_409_CONFLICT)
    except Shop.DoesNotExist:
        return Response({"error": "Shop not found"}, status=status.HTTP_404_NOT_FOUND)
    except Exception:
        # log the details for us, but don't show internal errors to customers
        logger.exception("Unexpected error for shop %s", shop_id)
        return Response({"error": "Something went wrong."}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
    

@extend_schema(summary="Place an order",
               description="Holds the ingredients and creates an unpaid order. Start paying with "
                           "POST /ordering/orders/{id}/payments/; the hold lasts as long as that payment. "
                           "Keep order_token: cancelling needs it.",
               request=OrderSerializer, responses={201: schema.OrderCreated, 400: OpenApiResponse(description="Invalid order: errors keyed by field."),
                          409: schema.Unavailable, 503: schema.Closed})
@api_view(['POST'])
@authentication_classes([])
@permission_classes([AllowAny])
@throttle_classes([ScopedRateThrottle])
def key_in_order(request): # handling orders with more than one drink
    serializer = OrderSerializer(data=request.data)
    if not serializer.is_valid():
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
    shop = serializer.validated_data['shop']
    items = serializer.validated_data['items']
    # one entry per drink ordered, so two of the same drink uses stock twice
    cart = [item['drink'].id for item in items if item.get('drink')]
    normal = OrderItem.Level.NORMAL
    needed = add_needs(menu_needs((item['drink'].id, item.get('size', OrderItem.Size.SMALL),
                                   item.get('sugar', normal), item.get('ice', normal))
                                  for item in items if item.get('drink')),
                       *(custom_needs(item['designer_lines']) for item in items if 'designer_lines' in item))
    closed = closed_reason(shop)
    if closed:
        return Response({'error': closed[0], 'reason': closed[1]}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
    # free up stock held by abandoned orders before checking this one
    expire_unpaid_orders(shop)
    with transaction.atomic():
        # lock this shop's stock so two kiosks can't sell the last cup at once
        list(Inventory.objects.select_for_update().filter(shop=shop))
        # ingredients under the dairy lock count as out of stock
        short = sorted(set(check_needs(shop, needed)) | (locked_ingredient_ids(shop) & set(needed)))
        if short:
            drinks = list(DrinkIngredient.objects.filter(drink_id__in=cart, ingredient_id__in=short)
                          .values_list('drink', flat=True).distinct())
            options = sorted({ingredient.code for item in items for ingredient, _, _ in item.get('designer_lines', [])
                              if ingredient.pk in short})
            return Response(
                {'error': 'order unavailable', 'drinks': drinks, 'ingredients': short, 'options': options},
                status=status.HTTP_409_CONFLICT)
        order = serializer.save()
        record_placed(order)
        hold_stock(order, needed)
        pickup.assign_pickup_codes(order)
    # the pickup codes and order token go only to whoever placed the order, never in other responses
    return Response({**OrderSerializer(order).data, 'order_token': order_token(order),
                     'pickup_pin': order.pickup_pin, 'pickup_qr': pickup.pickup_qr(order)},
                    status=status.HTTP_201_CREATED)


@extend_schema(summary="Collect an order at the machine",
               description="The pickup screen sends the 6-digit pickup PIN the customer typed, or the token from "
                           "their scanned pickup QR code. If the machine put the order in a pickup locker, the reply "
                           "lists the doors being opened (`unlocks`); follow each with GET "
                           "/ordering/pickup/unlocks/{id}/. The order becomes COLLECTED once a door has opened. "
                           "Without a locker it becomes COLLECTED at once and `unlocks` is empty. Entering the "
                           "code again soon after collecting opens the locker again if a cup is still inside "
                           "(`reopened`). Limited to a few attempts a minute per machine, so PINs can't be guessed.",
               request=schema.PickupRequest,
               responses={200: schema.PickupReply, 400: schema.Error, 404: schema.PickupFailed, 409: schema.PickupFailed,
                          429: OpenApiResponse(description="Too many attempts; wait a minute.")})
@api_view(['POST'])
@authentication_classes([])
@permission_classes([AllowAny])
@throttle_classes([ScopedRateThrottle])
def collect_order(request):
    shop = request.data.get('shop')
    if not str(shop).isdigit():
        return Response({'error': "Invalid or missing shop."}, status=status.HTTP_400_BAD_REQUEST)
    shop = int(shop)
    # wrong codes count per shop as well as per address, so guessing from many addresses is no faster
    failures_key = f'pickup-failures:{shop}:{int(time.time() // 60)}'
    if cache.get(failures_key, 0) >= settings.PICKUP_FAILURES_PER_SHOP_PER_MINUTE:
        logger.warning("Pickup at shop %s paused: too many wrong codes this minute", shop)
        return Response({'error': "Too many attempts. Please wait a minute and try again.", 'reason': 'too_many'},
                        status=status.HTTP_429_TOO_MANY_REQUESTS, headers={'Retry-After': '60'})
    try:
        order = pickup.collect(shop, str(request.data.get('code', '')))
    except pickup.PickupError as e:
        if e.reason == 'not_found':
            cache.add(failures_key, 0, 120)
            try:
                cache.incr(failures_key)
            except ValueError:
                pass
        return Response({'error': str(e), 'reason': e.reason}, status=e.status)
    return Response({**OrderSerializer(order).data,
                     'unlocks': [lockers.unlock_view(u) for u in order.unlocks],
                     'reopened': any(u.requested_by == 'pickup:reopen' for u in order.unlocks)})


@extend_schema(summary="Has the locker door opened?",
               description="The pickup screen asks this every second or so after a code was accepted. PENDING "
                           "while the machine is opening the door, then OPENED, or FAILED with a reason (the "
                           "customer can enter their code again). The id comes from POST /ordering/pickup/.",
               responses={200: schema.LockerUnlock, 404: schema.Error,
                          429: OpenApiResponse(description="Asked too often; slow down.")})
@api_view(['GET'])
@authentication_classes([])
@permission_classes([AllowAny])
@throttle_classes([ScopedRateThrottle])
def unlock_status(request, unlock_id):
    unlock = LockerUnlock.objects.select_related('locker').filter(pk=unlock_id).first()
    if unlock is None:
        return Response({'error': "No such locker request."}, status=status.HTTP_404_NOT_FOUND)
    if unlock.status == LockerUnlock.Status.PENDING and lockers.expire_stale(unlock.locker.shop_id):
        unlock.refresh_from_db()
    return Response(lockers.unlock_view(unlock))


# ScopedRateThrottle reads the scope from the view; see DEFAULT_THROTTLE_RATES in settings
collect_order.cls.throttle_scope = 'pickup'
unlock_status.cls.throttle_scope = 'pickup_status'
key_in_order.cls.throttle_scope = 'orders'


# what the machine may report; refunds and the rest are decided by staff
MACHINE_STEPS = {Order.Status.PREPARING, Order.Status.READY, Order.Status.FAILED}


@extend_schema(summary="Report progress making an order (kiosk edge service only)",
               description="The machine's edge service reports each step: PREPARING when it starts (or "
                           "retries) the drink, READY when it can be collected, FAILED if it couldn't be "
                           "made, with a reason for staff. With READY, `lockers` lists the pickup locker numbers the "
                           "cups were put in (usually one); the customer's code then opens those doors. Only "
                           "orders at the kiosk's own shop. Sending the "
                           "status the order already has is accepted, so a repeated report is harmless.",
               request=schema.ProgressRequest,
               responses={200: schema.ProgressReply, 400: schema.Error, 404: schema.Error, 409: schema.ProgressRefused})
@api_view(['POST'])
@authentication_classes([KioskKeyAuthentication])
@permission_classes([IsKiosk])
def report_progress(request, order_id):
    kiosk = request.auth
    to = request.data.get('status')
    if not isinstance(to, str) or to not in MACHINE_STEPS:
        return Response({'error': "status must be PREPARING, READY or FAILED."}, status=status.HTTP_400_BAD_REQUEST)
    reason = str(request.data.get('reason') or '')
    numbers = request.data.get('lockers') or []
    if not isinstance(numbers, list) or not all(type(n) is int and 0 < n < 1000 for n in numbers):
        return Response({'error': "lockers must be a list of locker numbers (1-999)."},
                        status=status.HTTP_400_BAD_REQUEST)
    order = Order.objects.filter(pk=order_id, shop_id=kiosk.shop_id).first()
    if order is None:
        return Response({'error': "No such order at this kiosk's shop."}, status=status.HTTP_404_NOT_FOUND)
    if order.status == to:
        return Response({'id': order.pk, 'status': order.status})  # a repeated report
    if not change_status(order, to, actor=f"machine:{kiosk.machine_id}", reason=reason):
        order.refresh_from_db()
        return Response({'error': f"Can't move an order from {order.status} to {to}.", 'status': order.status},
                        status=status.HTTP_409_CONFLICT)
    if to == Order.Status.FAILED:
        # refunded automatically after AUTO_REFUND_FAILED_AFTER_MINUTES unless the machine retries it
        logger.error("Order %s couldn't be made at %s: %s", order.pk, kiosk.machine_id, reason or "no reason given")
        Kiosk.objects.filter(pk=kiosk.pk).update(consecutive_failures=F('consecutive_failures') + 1)
        kiosk.refresh_from_db(fields=['consecutive_failures'])
        if kiosk.consecutive_failures == settings.MACHINE_FAILURES_TO_PAUSE:
            logger.error("Machine %s failed %s drinks in a row; its shop stops selling until it's checked",
                         kiosk.machine_id, kiosk.consecutive_failures)
    elif to == Order.Status.READY:
        lockers.load(order, numbers, actor=f"machine:{kiosk.machine_id}")
        if kiosk.consecutive_failures:
            Kiosk.objects.filter(pk=kiosk.pk).update(consecutive_failures=0)
    return Response({'id': order.pk, 'status': order.status})
