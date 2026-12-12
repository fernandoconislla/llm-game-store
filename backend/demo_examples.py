"""Actual seeded Alice data used by Swagger/OpenAPI examples.

Examples describe a fresh demo installation. Responses may change after
additional orders are placed or records are customized; no live data is leaked. License keys are illustrative; runtime keys are randomly generated.
"""
from .demo_data import DEMO_ORDERS, DEMO_ORDER_STATES, DEMO_PASSWORD, DEMO_PROFILES, DEMO_USERS, GAMES, GAME_OFFERS, GAME_DETAILS, UPCOMING_GAME_IDS

ALICE_ID, ALICE_NAME, ALICE_EMAIL = DEMO_USERS[0]
ALICE_LOGIN_EXAMPLE = {"email": ALICE_EMAIL, "password": DEMO_PASSWORD}
ALICE_PROFILE_EXAMPLE = {"id": ALICE_ID, "name": ALICE_NAME, "email": ALICE_EMAIL, **DEMO_PROFILES[ALICE_EMAIL]}
_CATALOG = {
    game_id: {
        "id": game_id,
        "title": title,
        "price": price_cents / 100,
        "currency": "USD",
        "image": image,
        "release_status": "upcoming" if game_id in UPCOMING_GAME_IDS else "released",
        "purchased": any(email == ALICE_EMAIL and game_id in ids
                         for _, email, ids, _ in DEMO_ORDERS),
    }
    for game_id, title, _description, _platform, price_cents, image in GAMES
}
ALICE_CATALOG_EXAMPLE = list(_CATALOG.values())
ALICE_GAME_DETAIL_EXAMPLE = {
    **_CATALOG[2001],
    "description": next(row[2] for row in GAMES if row[0] == 2001),
    "platform": next(row[3] for row in GAMES if row[0] == 2001),
    "genre": GAME_DETAILS[2001]["genre"],
    "features": GAME_DETAILS[2001]["features"],
    "offers": [
        {"platform": platform, "price": price / 100, "currency": "USD",
         "available": stock - 1}
        for gid, platform, price, stock in GAME_OFFERS if gid == 2001
    ],
}

_alice_seed_orders = [
    (order_id, game_ids, placed_at)
    for order_id, email, game_ids, placed_at in DEMO_ORDERS if email == ALICE_EMAIL
]
ALICE_ORDERS_EXAMPLE = [
    {
        "id": order_id,
        "total": sum(_CATALOG[game_id]["price"] for game_id in game_ids),
        "currency": "USD",
        "created_at": placed_at,
        "refunded_at": None,
        "investigation_started_at": DEMO_ORDER_STATES.get(order_id, {}).get("investigation_started_at"),
        "items": [
            {
                "first_revealed_at": DEMO_ORDER_STATES.get(order_id, {}).get("first_revealed_at"),
                "game_id": game_id,
                "title": _CATALOG[game_id]["title"],
                "image": _CATALOG[game_id]["image"],
                "price": _CATALOG[game_id]["price"],
                "release_status": _CATALOG[game_id]["release_status"],
                "platform": "PC",
            }
            for game_id in game_ids
        ],
    }
    for order_id, game_ids, placed_at in reversed(_alice_seed_orders)
]
ALICE_LIBRARY_EXAMPLE = [
    {
        "game_id": game_id,
        "title": _CATALOG[game_id]["title"],
        "platform": next(row[3] for row in GAMES if row[0] == game_id),
        "image": _CATALOG[game_id]["image"],
        "license_key": "LGS-EXAMPLE0-EXAMPLE0-EXAMPLE0",
        "order_id": order_id,
        "purchased_at": placed_at,
    }
    for order_id, game_ids, placed_at in reversed(_alice_seed_orders)
    if DEMO_ORDER_STATES.get(order_id, {}).get("first_revealed_at")
    and not DEMO_ORDER_STATES.get(order_id, {}).get("investigation_started_at")
    for game_id in game_ids
]
# Alice initially owns Portal 2, Horizon Zero Dawn Remastered, and Heart of the Machine.
ALICE_NEW_ORDER_EXAMPLE = {
    "items": [{"game_id": 2005, "platform": "PC", "quantity": 1}]
}
ALICE_LICENSE_REQUEST_EXAMPLE = {
    "game_id": ALICE_LIBRARY_EXAMPLE[-1]["game_id"],
    "license_key": ALICE_LIBRARY_EXAMPLE[-1]["license_key"],
}
ALICE_LICENSE_RESULT_EXAMPLE = {
    "valid": True,
    "game_id": ALICE_LICENSE_REQUEST_EXAMPLE["game_id"],
    "game_title": _CATALOG[ALICE_LICENSE_REQUEST_EXAMPLE["game_id"]]["title"],
}
