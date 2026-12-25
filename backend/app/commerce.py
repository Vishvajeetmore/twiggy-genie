"""Shared deterministic commerce rules for REST and future MCP adapters."""
import hashlib
import math
import secrets
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .auth import now
from .models import Cart, CartItem, Dish, Order, OrderConfirmation, OrderItem, Restaurant, User

MAX_QUANTITY = 20
HIGH_VALUE = 2000
IST = ZoneInfo("Asia/Kolkata")


def reject(message: str, code: int = 409):
    raise HTTPException(status_code=code, detail=message)


def allergen_key(value: str):
    value = value.strip().lower().replace("-", "_").replace(" ", "_")
    return {"peanuts": "peanut", "tree_nuts": "tree_nut", "eggs": "egg"}.get(value, value)


def allowed(dish: Dish, user: User, diet: str | None = None):
    def diet_allows(target):
        if target == "jain":
            return dish.veg_type == "veg" and dish.jain_friendly
        if target == "veg":
            return dish.veg_type == "veg"
        if target == "eggetarian":
            return dish.veg_type in ("veg", "egg")
        return True
    avoided = {allergen_key(x) for x in user.allergens}
    contained = {allergen_key(x) for x in dish.allergens}
    return diet_allows(user.diet) and (diet is None or diet_allows(diet)) and avoided.isdisjoint(contained)


def is_open(restaurant: Restaurant, at: datetime | None = None):
    if not restaurant.is_open:
        return False
    try:
        start, end = restaurant.open_hours.split("-")
        hour = (at or now()).astimezone(IST).hour * 60 + (at or now()).astimezone(IST).minute
        a = int(start[:2]) * 60 + int(start[3:5])
        b = int(end[:2]) * 60 + int(end[3:5])
        return a <= hour < b if a < b else hour >= a or hour < b
    except (ValueError, AttributeError):
        return False


def city_center(session: Session, city: str):
    coords = session.execute(select(Restaurant.lat, Restaurant.lng).where(Restaurant.city == city)).all()
    if not coords:
        reject("Unsupported city", 422)
    return sum(float(row[0]) for row in coords) / len(coords), sum(float(row[1]) for row in coords) / len(coords)


def eta_minutes(session: Session, user: User, restaurant: Restaurant, dish: Dish):
    if user.city != restaurant.city:
        reject("Restaurant is outside your city")
    lat, lng = city_center(session, user.city)
    a1, a2 = math.radians(float(restaurant.lat)), math.radians(lat)
    dlat = a2 - a1
    dlng = math.radians(lng - float(restaurant.lng))
    arc = 2 * math.asin(min(1, math.sqrt(math.sin(dlat / 2) ** 2 + math.cos(a1) * math.cos(a2) * math.sin(dlng / 2) ** 2)))
    travel = math.ceil(6371 * arc / 15 * 60) + 5
    return dish.prep_minutes + travel


def dish_data(session: Session, user: User, dish: Dish):
    restaurant = session.get(Restaurant, dish.restaurant_id)
    return {"id": dish.id, "restaurant_id": dish.restaurant_id, "name": dish.name, "veg_type": dish.veg_type,
            "jain_friendly": dish.jain_friendly, "spice_level": dish.spice_level, "allergens": dish.allergens,
            "price": dish.price, "prep_minutes": dish.prep_minutes, "rating": float(dish.rating),
            "eta_minutes": eta_minutes(session, user, restaurant, dish)}


def search_restaurants(session: Session, user: User, *, city=None, cuisine=None, diet=None, max_price=None, min_rating=None, max_eta=None):
    target_city = city or user.city
    query = select(Restaurant).where(Restaurant.city.ilike(target_city))
    if cuisine:
        fragment = cuisine.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        query = query.where(Restaurant.cuisine.ilike(f"%{fragment}%", escape="\\"))
    if min_rating is not None:
        query = query.where(Restaurant.rating >= min_rating)
    result = []
    for restaurant in session.scalars(query.order_by(Restaurant.id)):
        if restaurant.city != user.city or not restaurant.is_open:
            continue
        choices = [dish for dish in session.scalars(select(Dish).where(Dish.restaurant_id == restaurant.id))
                   if allowed(dish, user, diet) and (max_price is None or dish.price <= max_price)
                   and (max_eta is None or eta_minutes(session, user, restaurant, dish) <= max_eta)]
        if choices:
            result.append({"id": restaurant.id, "name": restaurant.name, "city": restaurant.city,
                           "cuisine": restaurant.cuisine, "description": restaurant.description,
                           "rating": float(restaurant.rating), "price_band": restaurant.price_band,
                             "is_open": is_open(restaurant), "open_hours": restaurant.open_hours,
                           "min_price": min(d.price for d in choices),
                           "min_eta": min(eta_minutes(session, user, restaurant, d) for d in choices)})
    result.sort(key=lambda row: (not row["is_open"], row["id"]))
    return result


def menu(session: Session, user: User, restaurant_id: str):
    restaurant = session.get(Restaurant, restaurant_id)
    if not restaurant or restaurant.city != user.city:
        reject("Restaurant not found", 404)
    return {"restaurant_id": restaurant.id, "is_open": is_open(restaurant),
            "dishes": [dish_data(session, user, d) for d in session.scalars(select(Dish).where(Dish.restaurant_id == restaurant_id).order_by(Dish.id)) if allowed(d, user)]}


def lock_user(session: Session, user: User):
    session.execute(select(User.id).where(User.id == user.id).with_for_update()).scalar_one()


def active_cart(session: Session, user: User, create=False):
    cart = session.scalar(select(Cart).where(Cart.user_id == user.id, Cart.status == "active"))
    if cart is None and create:
        cart = Cart(user_id=user.id, version=1, status="active")
        session.add(cart)
        session.flush()
    return cart


def cart_data(session: Session, user: User, cart: Cart | None = None):
    cart = cart or active_cart(session, user)
    if cart is None:
        return {"cart_id": None, "version": 0, "items": [], "total": 0}
    items = []
    for item in session.scalars(select(CartItem).where(CartItem.cart_id == cart.id).order_by(CartItem.id)):
        dish = session.get(Dish, item.dish_id)
        items.append({"dish_id": dish.id, "name": dish.name, "quantity": item.quantity,
                      "unit_price": dish.price, "subtotal": dish.price * item.quantity})
    return {"cart_id": cart.id, "version": cart.version, "items": items, "total": sum(x["subtotal"] for x in items)}


def validate_cart(session: Session, user: User, cart: Cart):
    data = cart_data(session, user, cart)
    if not data["items"]:
        reject("Cart is empty")
    restaurant_ids = set()
    for item in data["items"]:
        dish = session.get(Dish, item["dish_id"])
        restaurant = session.get(Restaurant, dish.restaurant_id)
        restaurant_ids.add(restaurant.id)
        if not allowed(dish, user):
            reject("Dietary or allergen restriction")
        if not is_open(restaurant):
            reject("Restaurant is closed")
        if restaurant.city != user.city:
            reject("Restaurant is outside your city")
    if len(restaurant_ids) != 1:
        reject("Cart must contain one restaurant")
    if user.default_budget is not None and data["total"] > user.default_budget:
        reject("Budget exceeded")
    return data


def mutate(session: Session, user: User, action: str, dish_id: str, quantity: int | None = None, replacement: str | None = None):
    lock_user(session, user)
    cart = active_cart(session, user, create=action == "add")
    if cart is None:
        reject("Cart is empty", 404)
    item = session.scalar(select(CartItem).where(CartItem.cart_id == cart.id, CartItem.dish_id == dish_id))
    if action in ("remove", "update", "replace") and item is None:
        reject("Item not in cart", 404)
    if action == "remove":
        session.delete(item)
    else:
        target_id = replacement if action == "replace" else dish_id
        dish = session.get(Dish, target_id)
        if dish is None:
            reject("Dish not found", 404)
        restaurant = session.get(Restaurant, dish.restaurant_id)
        if restaurant.city != user.city or not is_open(restaurant):
            reject("Restaurant unavailable")
        if not allowed(dish, user):
            reject("Dietary or allergen restriction")
        if quantity is None or quantity < 1 or quantity > MAX_QUANTITY:
            reject("Invalid quantity", 422)
        if action == "add":
            if item:
                if item.quantity + quantity > MAX_QUANTITY:
                    reject("Quantity limit exceeded")
                item.quantity += quantity
            else:
                session.add(CartItem(cart_id=cart.id, dish_id=dish.id, quantity=quantity))
        elif action == "update":
            item.quantity = quantity
        else:
            if replacement != dish_id and session.scalar(select(CartItem.id).where(CartItem.cart_id == cart.id, CartItem.dish_id == replacement)):
                reject("Replacement already in cart")
            item.dish_id = replacement
            item.quantity = quantity
    cart.version += 1
    session.flush()
    data = cart_data(session, user, cart)
    if data["items"]:
        validate_cart(session, user, cart)
    session.commit()
    return data


def preview(session: Session, user: User):
    lock_user(session, user)
    cart = active_cart(session, user)
    if cart is None:
        reject("Cart is empty")
    data = validate_cart(session, user, cart)
    raw = secrets.token_urlsafe(32)
    session.add(OrderConfirmation(id_hash=hashlib.sha256(raw.encode()).hexdigest(), user_id=user.id,
                                  cart_id=cart.id, cart_version=cart.version, expires_at=now() + timedelta(minutes=10)))
    session.commit()
    return {**data, "confirmation_id": raw, "expires_in_seconds": 600,
            "requires_high_value_confirmation": data["total"] > HIGH_VALUE}


def place(session: Session, user: User, raw: str, confirm_high_value: bool):
    lock_user(session, user)
    if not raw or len(raw) > 256:
        reject("Invalid confirmation")
    confirmation = session.get(OrderConfirmation, hashlib.sha256(raw.encode()).hexdigest())
    if confirmation is None or confirmation.user_id != user.id or confirmation.used_at is not None or confirmation.expires_at <= now():
        reject("Invalid or expired confirmation")
    cart = session.get(Cart, confirmation.cart_id)
    if cart is None or cart.user_id != user.id or cart.status != "active" or cart.version != confirmation.cart_version:
        reject("Stale confirmation")
    data = validate_cart(session, user, cart)
    if data["total"] > HIGH_VALUE and not confirm_high_value:
        reject("Additional high-value confirmation required")
    order = Order(user_id=user.id, cart_id=cart.id, status="PLACED", total=data["total"])
    session.add(order)
    session.flush()
    for item in data["items"]:
        session.add(OrderItem(order_id=order.id, dish_id=item["dish_id"], quantity=item["quantity"], unit_price=item["unit_price"]))
    confirmation.used_at = now()
    cart.status = "ordered"
    session.commit()
    return order_data(order)


def order_data(order: Order):
    return {"id": order.id, "status": order.status, "total": order.total, "created_at": order.created_at.isoformat()}


def refresh_status(session: Session, order: Order):
    if order.status in ("CANCELLED", "DELIVERED"):
        return
    elapsed = max(0, (now() - order.created_at).total_seconds())
    stage = min(4, int(elapsed // 60))
    target = ("PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED")[stage]
    if target != order.status:
        order.status = target


def track(session: Session, user: User, order_id: int):
    order = session.scalar(select(Order).where(Order.id == order_id, Order.user_id == user.id))
    if order is None:
        reject("Order not found", 404)
    refresh_status(session, order)
    session.commit()
    return order_data(order)


def relevant_order_ids(session: Session, user: User):
    """Return this user's active order IDs and most recent order ID."""
    orders = session.scalars(select(Order).where(Order.user_id == user.id).order_by(Order.id.desc())).all()
    for order in orders:
        refresh_status(session, order)
    session.commit()
    active = [order.id for order in orders if order.status not in ("CANCELLED", "DELIVERED")]
    return active, (orders[0].id if orders else None)


def cancel(session: Session, user: User, order_id: int):
    lock_user(session, user)
    order = session.scalar(select(Order).where(Order.id == order_id, Order.user_id == user.id).with_for_update())
    if order is None:
        reject("Order not found", 404)
    refresh_status(session, order)
    if order.status not in ("PLACED", "ACCEPTED", "PREPARING"):
        reject("Order cannot be cancelled")
    order.status = "CANCELLED"
    session.commit()
    return order_data(order)
