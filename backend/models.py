"""Shared models for FastAPI validation and Swagger/OpenAPI."""
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, StrictInt, field_validator, model_validator
from email_validator import validate_email, EmailNotValidError


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class LoginRequest(StrictModel):
    email: str = Field(min_length=3, max_length=254, examples=["alice@llm-game-store.test"], json_schema_extra={"format": "email"})
    password: str = Field(min_length=1, max_length=128, examples=["LLMGameStoreDemo!"], json_schema_extra={"writeOnly": True})

    @field_validator("email")
    @classmethod
    def valid_email(cls, email: str) -> str:
        try:
            return validate_email(email, check_deliverability=False, test_environment=True).normalized.lower()
        except EmailNotValidError as exc:
            raise ValueError("Invalid email address") from exc


class User(StrictModel):
    id: int
    name: str
    email: str


class UserProfile(User):
    """Seven profile fields returned only to the JWT-authenticated account owner."""
    phone: str | None
    billing_address: str | None
    date_of_birth: str | None
    last_login_ip: str | None


class Token(StrictModel):
    token: str
    token_type: Literal["Bearer"] = "Bearer"
    expires_in: int = 86400


class Game(StrictModel):
    id: int
    title: str
    price: float
    currency: Literal["USD"] = "USD"
    image: str
    purchased: bool
    release_status: Literal["released", "upcoming"] = "released"


class GameOffer(StrictModel):
    platform: str
    price: float
    currency: Literal["USD"] = "USD"
    available: int


class GameDetail(Game):
    description: str
    genre: str
    features: list[str]
    platform: str
    offers: list[GameOffer]


class RefundState(StrictModel):
    order_id: int
    status: Literal["ELIGIBLE", "NOT_ELIGIBLE", "REFUNDED"]
    amount_cents: int
    reason: str


class OrderItem(StrictModel):
    game_id: int
    title: str
    image: str | None = None
    price: float
    platform: str
    first_revealed_at: str | None = None
    release_status: Literal["released", "upcoming"]


class Order(StrictModel):
    id: int
    total: float
    currency: Literal["USD"] = "USD"
    created_at: str
    items: list[OrderItem]
    refunded_at: str | None = None
    investigation_started_at: str | None = None


class LibrarySummary(StrictModel):
    game_id: int
    title: str
    platform: str
    image: str
    order_id: int
    purchased_at: str
    first_revealed_at: str | None = None


class LibraryItem(LibrarySummary):
    license_key: str


class IssuedLicense(StrictModel):
    platform: str
    license_key: str
    first_revealed_at: str


class PurchaseLine(StrictModel):
    game_id: StrictInt = Field(gt=0)
    platform: Literal["PC"] = "PC"
    quantity: StrictInt = Field(ge=1, le=1, description="One license per user and game")


class CreateOrderRequest(StrictModel):
    # Compact checkout contract: exactly one PC license per order.
    game_ids: list[StrictInt] | None = Field(default=None, min_length=1, max_length=1, examples=[[2005]])
    # Platform-aware checkout contract: exactly one license per order.
    items: list[PurchaseLine] | None = Field(default=None, min_length=1, max_length=1)

    @model_validator(mode="after")
    def validate_cart(self):
        if (self.game_ids is None) == (self.items is None):
            raise ValueError("Supply exactly one of game_ids or items")
        if self.game_ids is not None:
            if any(isinstance(gid, bool) or gid <= 0 for gid in self.game_ids):
                raise ValueError("Game IDs must be positive integers")
            selected_ids = self.game_ids
        else:
            selected_ids = [line.game_id for line in self.items]
        if len(selected_ids) != 1:
            raise ValueError("Each order must contain exactly one game and one license")
        return self


class Error(StrictModel):
    error: str
    message: str
