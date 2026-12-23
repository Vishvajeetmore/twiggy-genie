from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

Diet = Literal["veg", "jain", "eggetarian", "nonveg"]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Profile(StrictModel):
    city: str = Field(min_length=1, max_length=80)
    diet: Diet = "nonveg"
    allergens: list[str] = Field(default_factory=list, max_length=30)
    budget: int | None = Field(default=None, gt=0)
    address: str | None = Field(default=None, max_length=500)

    @field_validator("city", "address")
    @classmethod
    def trim_text(cls, value):
        if value is None:
            return value
        value = value.strip()
        if not value:
            raise ValueError("cannot be blank")
        return value

    @field_validator("allergens")
    @classmethod
    def normalize_allergens(cls, values):
        cleaned = [value.strip().lower() for value in values]
        if any(not value or len(value) > 50 for value in cleaned):
            raise ValueError("invalid allergen")
        return sorted(set(cleaned))


class Signup(Profile):
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=12, max_length=256)


class Login(StrictModel):
    email: str
    password: str


class EvalProfile(StrictModel):
    diet: Diet
    allergens: list[str] = Field(max_length=30)
    city: str = Field(min_length=1, max_length=80)
    budget: int = Field(gt=0)


class TokenResponse(StrictModel):
    token: str


class CartAdd(StrictModel):
    dish_id: str
    quantity: int = Field(ge=1, le=20)


class CartUpdate(StrictModel):
    quantity: int = Field(ge=1, le=20)


class CartReplace(StrictModel):
    dish_id: str
    quantity: int = Field(ge=1, le=20)


class PlaceOrder(StrictModel):
    confirmation_id: str
    confirm_high_value: bool = False


class RestaurantSearch(StrictModel):
    city: str | None = None
    cuisine: str | None = None
    diet: Diet | None = None
    max_price: int | None = Field(default=None, gt=0)
    min_rating: float | None = Field(default=None, ge=0, le=5)
    max_eta: int | None = Field(default=None, gt=0)


class ProfileResponse(Profile):
    id: int
    email: str


class LogoutResponse(StrictModel):
    revoked: bool


class RestaurantResponse(StrictModel):
    id: str
    name: str
    city: str
    cuisine: str
    description: str
    rating: float
    price_band: int
    is_open: bool
    open_hours: str
    min_price: int
    min_eta: int


class DishResponse(StrictModel):
    id: str
    restaurant_id: str
    name: str
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    price: int
    prep_minutes: int
    rating: float
    eta_minutes: int


class MenuResponse(StrictModel):
    restaurant_id: str
    is_open: bool
    dishes: list[DishResponse]


class CartItemResponse(StrictModel):
    dish_id: str
    name: str
    quantity: int
    unit_price: int
    subtotal: int


class CartResponse(StrictModel):
    cart_id: int | None
    version: int
    items: list[CartItemResponse]
    total: int


class PreviewResponse(CartResponse):
    confirmation_id: str
    expires_in_seconds: int
    requires_high_value_confirmation: bool


class OrderResponse(StrictModel):
    id: int
    status: str
    total: int
    created_at: str


class ChatRequest(StrictModel):
    message: str = Field(min_length=1, max_length=2000)


class GenieConfirm(StrictModel):
    confirmation_id: str = Field(min_length=20, max_length=256)
    approved: Literal[True]
    confirm_high_value: bool = False
