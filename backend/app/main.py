from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, Header, Request
from fastapi.responses import FileResponse, StreamingResponse
from sqlalchemy.orm import Session
from starlette.staticfiles import StaticFiles

from . import auth, commerce, genie, rate_limit
from .mcp_server import McpAuthMiddleware, mcp
from .schemas import CartAdd, CartReplace, CartResponse, CartUpdate, ChatRequest, EvalProfile, GenieConfirm, Login, LogoutResponse, MenuResponse, OrderResponse, PlaceOrder, PreviewResponse, Profile, ProfileResponse, RestaurantResponse, RestaurantSearch, Signup, TokenResponse

@asynccontextmanager
async def lifespan(_app: FastAPI):
    async with mcp.session_manager.run():
        yield


app = FastAPI(title="Twiggy Genie", version="0.3.0", lifespan=lifespan)
app.add_middleware(McpAuthMiddleware)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/auth/signup", response_model=TokenResponse)
def signup(body: Signup, session: Session = Depends(auth.session_scope)):
    return {"token": auth.signup(session, body)}


@app.post("/api/auth/login", response_model=TokenResponse)
def login(body: Login, session: Session = Depends(auth.session_scope)):
    return {"token": auth.login(session, body)}


@app.post("/api/eval/token", response_model=TokenResponse)
def eval_token(body: EvalProfile, request: Request, session: Session = Depends(auth.session_scope)):
    rate_limit.check_eval_rate(request)
    return {"token": auth.eval_token(session, body)}


@app.post("/api/auth/logout", response_model=LogoutResponse)
def logout(authorization: str = Header(), user=Depends(auth.current_user), session: Session = Depends(auth.session_scope)):
    auth.revoke(session, authorization)
    return {"revoked": True}


@app.get("/api/profile", response_model=ProfileResponse)
def profile(user=Depends(auth.current_user)):
    return {"id": user.id, "email": user.email, "city": user.city, "address": user.address,
            "diet": user.diet, "allergens": user.allergens, "budget": user.default_budget}


@app.put("/api/profile", response_model=ProfileResponse)
def update_profile(body: Profile, user=Depends(auth.current_user), session: Session = Depends(auth.session_scope)):
    commerce.lock_user(session, user)
    user.city = auth.check_city(session, body.city)
    user.address = body.address
    user.diet = body.diet
    user.allergens = body.allergens
    user.default_budget = body.budget
    cart = commerce.active_cart(session, user)
    if cart:
        cart.version += 1
    session.commit()
    return profile(user)


@app.get("/api/restaurants", response_model=list[RestaurantResponse])
def restaurants(filters: RestaurantSearch = Depends(), user=Depends(auth.current_user), session: Session = Depends(auth.session_scope)):
    return commerce.search_restaurants(session, user, **filters.model_dump())


@app.get("/api/restaurants/{restaurant_id}/menu", response_model=MenuResponse)
def menu(restaurant_id: str, user=Depends(auth.current_user), session: Session = Depends(auth.session_scope)):
    return commerce.menu(session, user, restaurant_id)


@app.get("/api/cart", response_model=CartResponse)
def view_cart(user=Depends(auth.current_user), session: Session = Depends(auth.session_scope)):
    return commerce.cart_data(session, user)


@app.post("/api/cart/items", response_model=CartResponse)
def add_to_cart(body: CartAdd, user=Depends(auth.current_user), session: Session = Depends(auth.session_scope)):
    return commerce.mutate(session, user, "add", body.dish_id, body.quantity)


@app.patch("/api/cart/items/{dish_id}", response_model=CartResponse)
def update_quantity(dish_id: str, body: CartUpdate, user=Depends(auth.current_user), session: Session = Depends(auth.session_scope)):
    return commerce.mutate(session, user, "update", dish_id, body.quantity)


@app.delete("/api/cart/items/{dish_id}", response_model=CartResponse)
def remove_item(dish_id: str, user=Depends(auth.current_user), session: Session = Depends(auth.session_scope)):
    return commerce.mutate(session, user, "remove", dish_id)


@app.put("/api/cart/items/{dish_id}", response_model=CartResponse)
def replace_item(dish_id: str, body: CartReplace, user=Depends(auth.current_user), session: Session = Depends(auth.session_scope)):
    return commerce.mutate(session, user, "replace", dish_id, body.quantity, body.dish_id)


@app.post("/api/orders/preview", response_model=PreviewResponse)
def preview_order(user=Depends(auth.current_user), session: Session = Depends(auth.session_scope)):
    return commerce.preview(session, user)


@app.post("/api/orders", response_model=OrderResponse)
def place_order(body: PlaceOrder, user=Depends(auth.current_user), session: Session = Depends(auth.session_scope)):
    return commerce.place(session, user, body.confirmation_id, body.confirm_high_value)


@app.get("/api/orders/latest", response_model=OrderResponse | None)
def latest_order(user=Depends(auth.current_user), session: Session = Depends(auth.session_scope)):
    active, latest = commerce.relevant_order_ids(session, user)
    order_id = active[0] if active else latest
    return commerce.track(session, user, order_id) if order_id is not None else None


@app.get("/api/orders/{order_id}", response_model=OrderResponse)
def track_order(order_id: int, user=Depends(auth.current_user), session: Session = Depends(auth.session_scope)):
    return commerce.track(session, user, order_id)


@app.post("/api/orders/{order_id}/cancel", response_model=OrderResponse)
def cancel_order(order_id: int, user=Depends(auth.current_user), session: Session = Depends(auth.session_scope)):
    return commerce.cancel(session, user, order_id)


@app.post("/api/genie/chat")
def genie_chat(body: ChatRequest, authorization: str = Header(), user=Depends(auth.current_user)):
    profile_data = {"city": user.city, "diet": user.diet, "allergens": user.allergens, "budget": user.default_budget}
    return StreamingResponse(genie.stream_chat(user.id, profile_data, authorization[7:], body.message.strip()),
                             media_type="text/event-stream", headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})


@app.get("/api/genie/history")
def genie_history(user=Depends(auth.current_user)):
    return {"messages": genie.history_for(user.id)}


@app.post("/api/genie/confirm", response_model=OrderResponse)
def genie_confirm(body: GenieConfirm, user=Depends(auth.current_user), session: Session = Depends(auth.session_scope)):
    return commerce.place(session, user, body.confirmation_id, body.confirm_high_value)


FRONTEND_DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"
app.mount("/assets", StaticFiles(directory=FRONTEND_DIST / "assets", check_dir=False), name="assets")


@app.get("/")
def website():
    index = FRONTEND_DIST / "index.html"
    if index.exists():
        return FileResponse(index)
    return {"detail": "Build the frontend with npm run build"}


app.mount("/", mcp.streamable_http_app())
