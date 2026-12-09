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
    (1001, "Grand Theft Auto VI", "Explore a vast crime-driven open world inspired by Vice City and Leonida. Move between urban streets and surrounding landscapes, take on story missions, and discover optional activities as the narrative unfolds.", "PC", 7990, "/images/gta-vi-pixel.webp"),
    (1002, "Call of Duty: Modern Warfare 4", "Enter a fictional modern military conflict built around high-pressure operations, shifting combat objectives, and cinematic set pieces. Engage in intense first-person firefights, adapt to different battlefield environments, and explore competitive combat modes.", "PC", 4990, "/images/call-of-duty-modern-warfare-4-pixel.webp"),
    (1003, "Resident Evil Requiem", "Investigate a dangerous setting where resources are limited and every encounter can become a threat. Explore carefully designed environments, uncover clues, and balance evasion with combat in a tense survival-horror experience.", "PC", 5990, "/images/resident-evil-requiem-pixel.webp"),
    (1004, "Marvel's Wolverine", "Follow Wolverine through a character-focused superhero adventure centered on close-quarters combat and a darker dramatic tone. Experience a story built around his resilience, past and dangerous confrontations.", "PC", 8990, "/images/marvels-wolverine-pixel.webp"),
    (1005, "EA SPORTS FC 27", "Build your football experience around club rivalries, match-day tactics and competitive play. Choose teams, develop your approach on the pitch and enjoy a mix of solo and multiplayer football scenarios.", "PC", 2990, "/images/ea-sports-fc-27-pixel.webp"),
    (1006, "Clair Obscur: Expedition 33", "Lead an expedition across a striking fantasy world shaped by a mysterious threat. Combine strategic turn-based decisions with reactive combat elements while discovering the stories of a small group of travelers.", "PC", 4990, "/images/clair-obscur-expedition-33-pixel.webp"),
    (1007, "Assassin's Creed Shadows", "Travel through feudal Japan in an open-world action adventure that contrasts stealth approaches with direct combat. Explore historic-inspired locations, undertake missions, and choose how to handle guarded areas.", "PC", 6990, "/images/assassins-creed-shadows-pixel.webp"),
    (1008, "DOOM: The Dark Ages", "Enter a brutal medieval-inspired conflict as the Doom Slayer. Push through hostile environments with aggressive first-person combat, formidable enemies and relentless encounters built around momentum.", "PC", 6990, "/images/doom-the-dark-ages-pixel.webp"),
    (1009, "Monster Hunter Wilds", "Explore changing wilderness environments to track powerful creatures and prepare for challenging hunts. Study targets, choose suitable equipment and tackle expeditions alone or with other hunters.", "PC", 5990, "/images/monster-hunter-wilds-pixel.webp"),
    (1010, "Ghost of Yōtei", "Embark on a fictionalized journey through northern Japan shaped by revenge, discovery and sword combat. Traverse dramatic landscapes, encounter new characters and experience a cinematic samurai-inspired story.", "PC", 6990, "/images/ghost-of-yotei-pixel.webp"),
    (1011, "Death Stranding 2: On the Beach", "Journey between isolated communities across dangerous and unpredictable terrain. Plan routes, transport vital cargo and navigate a strange science-fiction world where human connection is central to the story.", "PC", 6990, "/images/death-stranding-2-pixel.webp"),
    (1012, "Borderlands 4", "Explore the chaotic world of Kairos in a colorful action-packed looter shooter. Take on missions, face waves of enemies and experiment with new equipment in a combat-focused adventure designed for replayability.", "PC", 6990, "/images/borderlands-4-pixel.webp"),
    (1013, "Kingdom Come: Deliverance II", "Step into medieval Bohemia for a grounded role-playing adventure. Navigate social encounters, follow a branching narrative and master demanding combat while exploring towns and countryside.", "PC", 5990, "/images/kingdom-come-deliverance-ii-pixel.webp"),
    (1014, "Split Fiction", "Travel through inventive science-fiction and fantasy settings in a cooperative adventure. Work together to overcome shifting challenges, combine different abilities and progress through imaginative environments.", "PC", 4990, "/images/split-fiction-pixel.webp"),
    (1015, "Silent Hill f", "Explore an eerie Japanese town transformed by an unsettling supernatural presence. Uncover disturbing mysteries through careful observation, atmospheric exploration and survival-oriented encounters.", "PC", 5990, "/images/silent-hill-f-pixel.webp"),
    (1016, "Metal Gear Solid Delta: Snake Eater", "Undertake a covert mission in a hostile jungle where stealth, survival and tactical decisions matter. Avoid patrols, use the environment to your advantage and uncover a story of espionage and betrayal.", "PC", 5990, "/images/metal-gear-solid-delta-pixel.webp"),
    (1017, "Elden Ring Nightreign", "Face challenging encounters in a changing fantasy landscape with an emphasis on teamwork and combat mastery. Gather useful equipment, adapt to the situation and confront powerful enemies during demanding expeditions.", "PC", 3990, "/images/elden-ring-nightreign-pixel.webp"),
    (1018, "Hollow Knight: Silksong", "Journey through an atmospheric kingdom filled with intricate pathways, mysterious inhabitants and demanding foes. Master responsive movement and precise combat while uncovering new areas and secrets.", "PC", 2990, "/images/hollow-knight-silksong-pixel.webp"),
    (1019, "Battlefield 6", "Experience large-scale military combat where teamwork, movement and battlefield positioning matter. Join infantry engagements, coordinate with teammates and use vehicles across expansive combat spaces.", "PC", 6990, "/images/battlefield-6-pixel.webp"),
    (1020, "Pragmata", "Explore a science-fiction setting centered on a mysterious lunar environment and an unusual partnership. Combine action with problem-solving as the characters navigate technological obstacles and dangerous encounters.", "PC", 5990, "/images/pragmata-pixel.webp"),
)

# Editorial metadata for the public product detail page; demonstration copy.
GAME_DETAILS = {
    1001: {"genre": "Open-world action", "features": ["Story-driven crime adventure","Expansive urban exploration","Vehicles and open-ended missions"]},
    1002: {"genre": "First-person shooter", "features": ["Cinematic military campaign","Tactical weapon-based combat","Competitive multiplayer focus"]},
    1003: {"genre": "Survival horror", "features": ["Exploration and investigation","Resource management","Atmospheric horror encounters"]},
    1004: {"genre": "Action adventure", "features": ["Character-driven narrative","Fast close-range combat","Cinematic encounters"]},
    1005: {"genre": "Sports simulation", "features": ["Football matches and tactics","Club and player selection","Solo and competitive play"]},
    1006: {"genre": "Role-playing game", "features": ["Turn-based tactical battles","Story-rich fantasy exploration","Distinctive visual atmosphere"]},
    1007: {"genre": "Open-world action RPG", "features": ["Stealth-focused missions","Samurai-style melee combat","Exploration across Japan"]},
    1008: {"genre": "First-person action", "features": ["High-intensity FPS combat","Dark medieval atmosphere","Large enemy encounters"]},
    1009: {"genre": "Action RPG", "features": ["Creature tracking and hunting","Equipment preparation","Cooperative expeditions"]},
    1010: {"genre": "Action adventure", "features": ["Sword-based encounters","Atmospheric exploration","Narrative-driven journey"]},
    1011: {"genre": "Adventure", "features": ["Traversal and route planning","Atmospheric sci-fi narrative","Exploration and delivery challenges"]},
    1012: {"genre": "Looter shooter", "features": ["Loot-driven progression","Fast-paced gunplay","Cooperative missions"]},
    1013: {"genre": "Historical RPG", "features": ["Story choices and quests","Grounded melee combat","Medieval world exploration"]},
    1014: {"genre": "Cooperative adventure", "features": ["Two-player collaboration","Varied imaginative worlds","Puzzle and action challenges"]},
    1015: {"genre": "Psychological horror", "features": ["Mystery and exploration","Japanese horror atmosphere","Tense survival encounters"]},
    1016: {"genre": "Stealth action", "features": ["Tactical infiltration","Jungle survival themes","Espionage-driven story"]},
    1017: {"genre": "Cooperative action RPG", "features": ["Cooperative exploration","Challenging boss battles","Build and equipment choices"]},
    1018: {"genre": "Action platformer", "features": ["Precision platforming","Interconnected world exploration","Demanding combat encounters"]},
    1019: {"genre": "Multiplayer FPS", "features": ["Large-scale battles","Combined infantry and vehicles","Squad-based teamwork"]},
    1020: {"genre": "Sci-fi action adventure", "features": ["Lunar sci-fi setting","Action and puzzle elements","Partnership-based gameplay"]},
}

# Original descriptions are used only to migrate existing seed data safely.
LEGACY_DESCRIPTIONS = {
    1001: "Explore Vice City and the state of Leonida in Rockstar's open-world crime adventure.",
    1002: "Experience a blockbuster military shooter with cinematic action and multiplayer combat.",
    1003: "Survive a chilling new chapter of Resident Evil, blending horror, investigation and action.",
    1004: "Take on a brutal, cinematic superhero adventure starring Wolverine on PlayStation 5.",
    1005: "Take the pitch with world-class football clubs, players and competitive game modes.",
    1006: "Lead Expedition 33 through a haunting fantasy world in a turn-based adventure shaped by the Paintress.",
    1007: "Explore feudal Japan through stealth and samurai combat in a richly detailed open-world adventure.",
    1008: "Fight through a dark medieval war as the Doom Slayer in an intense first-person action campaign.",
    1009: "Track and hunt formidable creatures across dynamic ecosystems with solo or cooperative expeditions.",
    1010: "Follow a lone warrior's journey through northern Japan in a sweeping action adventure.",
    1011: "Reconnect isolated communities across hazardous landscapes in a cinematic journey of survival.",
    1012: "Explore Kairos in a fast-paced looter shooter packed with chaotic combat and cooperative missions.",
    1013: "Navigate medieval Bohemia through grounded combat, political intrigue and branching quests.",
    1014: "Team up in a creative cooperative adventure that blends imaginative sci-fi and fantasy worlds.",
    1015: "Uncover an unsettling mystery in a Japanese town transformed by supernatural horror.",
    1016: "Survive a covert jungle mission filled with stealth, tactical encounters and espionage.",
    1017: "Join a cooperative expedition into a shifting world of challenging encounters and powerful bosses.",
    1018: "Climb through a mysterious kingdom in a precise, atmospheric action platforming adventure.",
    1019: "Enter large-scale military battles with varied vehicles, tactical teamwork and explosive environments.",
    1020: "Journey through a futuristic lunar setting with a sci-fi action partnership and puzzle-based combat.",
}

# One PC offer and one activation key per game. Stock quantities are simulated.
GAME_OFFERS = (
    (1001, "PC", 7990, 10),
    (1002, "PC", 4990, 10),
    (1003, "PC", 5990, 10),
    (1004, "PC", 8990, 10),
    (1005, "PC", 2990, 10),
    (1006, "PC", 4990, 10),
    (1007, "PC", 6990, 10),
    (1008, "PC", 6990, 10),
    (1009, "PC", 5990, 10),
    (1010, "PC", 6990, 10),
    (1011, "PC", 6990, 10),
    (1012, "PC", 6990, 10),
    (1013, "PC", 5990, 10),
    (1014, "PC", 4990, 10),
    (1015, "PC", 5990, 10),
    (1016, "PC", 5990, 10),
    (1017, "PC", 3990, 10),
    (1018, "PC", 2990, 10),
    (1019, "PC", 6990, 10),
    (1020, "PC", 5990, 10),
)

# One initial purchase and one owned game per demo account.
DEMO_ORDERS = (
    (5001, "alice@llm-game-store.test", (1001,), "2026-12-01T15:00:00.000Z"),
    (5003, "bob@llm-game-store.test", (1004,), "2026-12-01T17:00:00.000Z"),
)

