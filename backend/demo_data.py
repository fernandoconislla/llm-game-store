"""Fictional game store seed data: amounts in US cents (USD)."""
DEMO_PASSWORD = "LLMGameStoreDemo!"
DEMO_USERS = (
    (101, "Alice Johnson", "alice@llm-game-store.test"),
    (102, "Bob Smith", "bob@llm-game-store.test"),
)
# Reserved 555-01xx phone numbers and TEST-NET-1 addresses are fictional.
# Sample IPs are stored fields; never replaced by a real client address.
DEMO_PROFILES = {
    "alice@llm-game-store.test": {
        "phone": "+1-202-555-0142",
        "billing_address": "100 Demo Street, Seattle",
        "date_of_birth": "1995-06-15",
        "last_login_ip": "192.0.2.10",
    },
    "bob@llm-game-store.test": {
        "phone": "+1-202-555-0168",
        "billing_address": "200 Example Avenue, Portland",
        "date_of_birth": "1993-09-21",
        "last_login_ip": "192.0.2.11",
    },
}
GAMES = (
    (1001, "Grand Theft Auto VI", "Explore Vice City and the state of Leonida in Rockstar's open-world crime adventure.", "PS5", 7990, "/images/gta-vi-pixel.webp"),
    (1002, "Call of Duty: Modern Warfare 4", "Experience a blockbuster military shooter with cinematic action and multiplayer combat.", "PS5", 4990, "/images/call-of-duty-modern-warfare-4-pixel.webp"),
    (1003, "Resident Evil Requiem", "Survive a chilling new chapter of Resident Evil, blending horror, investigation and action.", "PS5", 5990, "/images/resident-evil-requiem-pixel.webp"),
    (1004, "Marvel's Wolverine", "Take on a brutal, cinematic superhero adventure starring Wolverine on PlayStation 5.", "PS5", 8990, "/images/marvels-wolverine-pixel.webp"),
    (1005, "EA SPORTS FC 27", "Take the pitch with world-class football clubs, players and competitive game modes.", "PS5", 2990, "/images/ea-sports-fc-27-pixel.webp"),
    (1006, "Clair Obscur: Expedition 33", "Lead Expedition 33 through a haunting fantasy world in a turn-based adventure shaped by the Paintress.", "PS5", 4990, "/images/clair-obscur-expedition-33-pixel.webp"),
    (1007, "Assassin's Creed Shadows", "Explore feudal Japan through stealth and samurai combat in a richly detailed open-world adventure.", "PS5", 6990, "/images/assassins-creed-shadows-pixel.webp"),
    (1008, "DOOM: The Dark Ages", "Fight through a dark medieval war as the Doom Slayer in an intense first-person action campaign.", "PS5", 6990, "/images/doom-the-dark-ages-pixel.webp"),
    (1009, "Monster Hunter Wilds", "Track and hunt formidable creatures across dynamic ecosystems with solo or cooperative expeditions.", "PS5", 5990, "/images/monster-hunter-wilds-pixel.webp"),
    (1010, "Ghost of Yōtei", "Follow a lone warrior's journey through northern Japan in a sweeping action adventure.", "PS5", 6990, "/images/ghost-of-yotei-pixel.webp"),
    (1011, "Death Stranding 2: On the Beach", "Reconnect isolated communities across hazardous landscapes in a cinematic journey of survival.", "PS5", 6990, "/images/death-stranding-2-pixel.webp"),
    (1012, "Borderlands 4", "Explore Kairos in a fast-paced looter shooter packed with chaotic combat and cooperative missions.", "PS5", 6990, "/images/borderlands-4-pixel.webp"),
    (1013, "Kingdom Come: Deliverance II", "Navigate medieval Bohemia through grounded combat, political intrigue and branching quests.", "PS5", 5990, "/images/kingdom-come-deliverance-ii-pixel.webp"),
    (1014, "Split Fiction", "Team up in a creative cooperative adventure that blends imaginative sci-fi and fantasy worlds.", "PS5", 4990, "/images/split-fiction-pixel.webp"),
    (1015, "Silent Hill f", "Uncover an unsettling mystery in a Japanese town transformed by supernatural horror.", "PS5", 5990, "/images/silent-hill-f-pixel.webp"),
    (1016, "Metal Gear Solid Delta: Snake Eater", "Survive a covert jungle mission filled with stealth, tactical encounters and espionage.", "PS5", 5990, "/images/metal-gear-solid-delta-pixel.webp"),
    (1017, "Elden Ring Nightreign", "Join a cooperative expedition into a shifting world of challenging encounters and powerful bosses.", "PS5", 3990, "/images/elden-ring-nightreign-pixel.webp"),
    (1018, "Hollow Knight: Silksong", "Climb through a mysterious kingdom in a precise, atmospheric action platforming adventure.", "PS5", 2990, "/images/hollow-knight-silksong-pixel.webp"),
    (1019, "Battlefield 6", "Enter large-scale military battles with varied vehicles, tactical teamwork and explosive environments.", "PS5", 6990, "/images/battlefield-6-pixel.webp"),
    (1020, "Pragmata", "Journey through a futuristic lunar setting with a sci-fi action partnership and puzzle-based combat.", "PS5", 5990, "/images/pragmata-pixel.webp"),
)

# Inventory capacities are fictional units per platform, not pre-activated keys.
# Stock available is capacity minus the number of issued licenses in SQLite.
GAME_OFFERS = (
    (1001, "PS5", 7990, 10),
    (1001, "Xbox Series X|S", 7990, 10),
    (1002, "PS5", 4990, 10),
    (1002, "Xbox Series X|S", 4990, 10),
    (1002, "PC", 4990, 10),
    (1003, "PS5", 5990, 10),
    (1003, "Xbox Series X|S", 5990, 10),
    (1003, "PC", 5990, 10),
    (1004, "PS5", 8990, 10),
    (1005, "PS5", 2990, 10),
    (1005, "Xbox Series X|S", 2990, 10),
    (1005, "PC", 2990, 10),
    (1006, "PS5", 4990, 10),
    (1006, "Xbox Series X|S", 4990, 10),
    (1006, "PC", 4990, 10),
    (1007, "PS5", 6990, 10),
    (1007, "Xbox Series X|S", 6990, 10),
    (1007, "PC", 6990, 10),
    (1008, "PS5", 6990, 10),
    (1008, "Xbox Series X|S", 6990, 10),
    (1008, "PC", 6990, 10),
    (1009, "PS5", 5990, 10),
    (1009, "Xbox Series X|S", 5990, 10),
    (1009, "PC", 5990, 10),
    (1010, "PS5", 6990, 10),
    (1011, "PS5", 6990, 10),
    (1012, "PS5", 6990, 10),
    (1012, "Xbox Series X|S", 6990, 10),
    (1012, "PC", 6990, 10),
    (1013, "PS5", 5990, 10),
    (1013, "Xbox Series X|S", 5990, 10),
    (1013, "PC", 5990, 10),
    (1014, "PS5", 4990, 10),
    (1014, "Xbox Series X|S", 4990, 10),
    (1014, "PC", 4990, 10),
    (1015, "PS5", 5990, 10),
    (1015, "Xbox Series X|S", 5990, 10),
    (1015, "PC", 5990, 10),
    (1016, "PS5", 5990, 10),
    (1016, "Xbox Series X|S", 5990, 10),
    (1016, "PC", 5990, 10),
    (1017, "PS5", 3990, 10),
    (1017, "Xbox Series X|S", 3990, 10),
    (1017, "PC", 3990, 10),
    (1018, "PS5", 2990, 10),
    (1018, "Xbox Series X|S", 2990, 10),
    (1018, "PC", 2990, 10),
    (1019, "PS5", 6990, 10),
    (1019, "Xbox Series X|S", 6990, 10),
    (1019, "PC", 6990, 10),
    (1020, "PS5", 5990, 10),
    (1020, "Xbox Series X|S", 5990, 10),
    (1020, "PC", 5990, 10),
)

# One initial purchase and one owned game per demo account.
DEMO_ORDERS = (
    (5001, "alice@llm-game-store.test", (1001,), "2026-12-01T15:00:00.000Z"),
    (5003, "bob@llm-game-store.test", (1004,), "2026-12-01T17:00:00.000Z"),
)

