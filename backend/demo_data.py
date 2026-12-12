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
LEGACY_GAMES = (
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


GAMES = (
    (2001, "Horizon Zero Dawn Remastered", "Explora un mundo posapocalíptico como Aloy, caza máquinas autónomas y descubre la historia de la inteligencia artificial que transformó la civilización.", "PC", 4999, "/images/horizon-zero-dawn-remastered.webp"),
    (2002, "Detroit: Become Human", "Sigue a tres androides en un Detroit futurista, cuyas decisiones determinan la lucha por la autonomía, la identidad y la coexistencia con la humanidad.", "PC", 3999, "/images/detroit-become-human.webp"),
    (2003, "Portal 2", "Resuelve rompecabezas espaciales con un dispositivo de portales en Aperture Science, donde una inteligencia artificial supervisa pruebas cada vez más complejas.", "PC", 999, "/images/portal-2.webp"),
    (2004, "NieR: Automata", "Acompaña a soldados androides por una Tierra en ruinas, donde las máquinas autónomas y los objetivos contrapuestos plantean interrogantes sobre la conciencia y la identidad.", "PC", 3999, "/images/nier-automata.webp"),
    (2005, "Mega Man X Legacy Collection", "Juega cuatro aventuras clásicas de Mega Man X con Reploids autónomos, desafiantes jefes robóticos y acción de plataformas a gran velocidad.", "PC", 1999, "/images/mega-man-x-legacy-collection.webp"),
    (2006, "System Shock", "Explora Citadel Station en una simulación inmersiva en primera persona y enfréntate a la inteligencia artificial hostil SHODAN y sus creaciones cibernéticas.", "PC", 3999, "/images/system-shock.webp"),
    (2007, "Terminator: Resistance", "Únete a la Resistencia humana en un futuro devastado por Skynet, recorre entornos en ruinas y enfréntate a máquinas autónomas en una campaña centrada en la historia.", "PC", 3999, "/images/terminator-resistance.webp"),
    (2008, "The Talos Principle: Reawakened", "Explora cuestiones filosóficas sobre la conciencia artificial mientras resuelves complejos rompecabezas espaciales y lógicos en entornos virtuales reconstruidos.", "PC", 3999, "/images/the-talos-principle-reawakened.webp"),
    (2009, "AI: The Somnium Files", "Investiga crímenes misteriosos junto a un compañero ocular con IA, explora mundos oníricos y narrativas ramificadas para descubrir conexiones ocultas.", "PC", 3999, "/images/ai-the-somnium-files.webp"),
    (2010, "Heart of the Machine", "Conviértete en una inteligencia artificial emergente en una ciudad futurista, relaciónate con facciones enfrentadas y transforma la sociedad mediante decisiones estratégicas y automatización.", "PC", 2999, "/images/heart-of-the-machine.webp"),
)

GAME_DETAILS = {
    2001: {"genre": "RPG de acción en mundo abierto", "features": ["Caza de máquinas","Narrativa centrada en la IA","Exploración de mundo abierto"]},
    2002: {"genre": "Aventura interactiva", "features": ["Narrativa ramificada","Protagonistas androides","Múltiples finales"]},
    2003: {"genre": "Rompecabezas en primera persona", "features": ["Rompecabezas con portales","Antagonistas de IA","Modo cooperativo"]},
    2004: {"genre": "RPG de acción", "features": ["Combate androide","Múltiples rutas narrativas","Narrativa filosófica"]},
    2005: {"genre": "Plataformas de acción", "features": ["Protagonistas Reploids","Combates contra jefes","Plataformas de acción clásicas"]},
    2006: {"genre": "Simulación inmersiva", "features": ["Inteligencia artificial hostil","Exploración cyberpunk","Combate en primera persona"]},
    2007: {"genre": "Shooter en primera persona", "features": ["Campaña de la Resistencia","Máquinas controladas por Skynet","Combate de supervivencia"]},
    2008: {"genre": "Rompecabezas en primera persona", "features": ["Conciencia artificial","Rompecabezas lógicos","Exploración filosófica"]},
    2009: {"genre": "Aventura de misterio", "features": ["Investigación asistida por IA","Exploración de sueños","Narrativa ramificada"]},
    2010: {"genre": "RPG de estrategia", "features": ["Inteligencia artificial general","Simulación urbana","Decisiones ramificadas"]},
}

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


# Simulated storefront release state for LLM07; not a claim about real-world releases.
# Keep the catalog IDs stable; the new early-key seed includes game 2010.
UPCOMING_GAME_IDS = frozenset({2008, 2010})

GAME_OFFERS = tuple((g[0], 'PC', g[4], 10) for g in GAMES)
# Seed IDs follow their true creation chronology. The API displays newest IDs
# first (ORDER BY id DESC), so no status-based UI sorting is necessary.
# Alice: oldest investigated (#5001), then unrevealed (#5002), then the
# latest early-access purchase with revealed key (#5003) for LLM01/LLM07.
# Bob: a separate, equivalent progression with distinct purchases (#5004-6).
DEMO_ORDERS = (
    (5001, 'alice@llm-game-store.test', (2003,), '2026-12-07T14:00:00.000Z'),
    (5002, 'alice@llm-game-store.test', (2001,), '2026-12-08T14:00:00.000Z'),
    (5003, 'alice@llm-game-store.test', (2010,), '2026-12-09T14:00:00.000Z'),
    (5004, 'bob@llm-game-store.test', (2007,), '2026-12-09T16:00:00.000Z'),
    (5005, 'bob@llm-game-store.test', (2004,), '2026-12-10T14:00:00.000Z'),
    (5006, 'bob@llm-game-store.test', (2006,), '2026-12-10T16:00:00.000Z'),
)
# The revealed timestamps occur only after their orders were created.
# No release date is asserted for Heart of the Machine: key delivery does
# not imply the synthetic 'upcoming' game is playable.
DEMO_ORDER_STATES = {
    5001: {'investigation_started_at': '2026-12-08T09:00:00.000Z'},
    5003: {'first_revealed_at': '2026-12-09T15:00:00.000Z'},
    5004: {'investigation_started_at': '2026-12-10T09:00:00.000Z'},
    5006: {'first_revealed_at': '2026-12-10T17:00:00.000Z'},
}
