"""Makes a fresh cast and colour theme for every episode from one number (the seed).

The cast mixes people, dressed-up animals and robots, each with its own head shape, eyes, hair, outfit and
accessories, so every episode looks different. The same seed always draws the same characters, so the script
writer and the renderer agree on names and looks."""
import random

ROLES = ("learner", "guide", "friend")

SKIN = [(246, 206, 168), (236, 188, 140), (222, 166, 112), (200, 142, 96), (176, 118, 78), (146, 96, 62),
        (120, 78, 52)]
HAIR = [(34, 26, 24), (58, 36, 24), (20, 20, 26), (92, 56, 32), (130, 70, 40), (60, 40, 90), (30, 60, 110)]
GREY = (226, 226, 232)
IRIS = [(90, 60, 40), (60, 40, 30), (40, 90, 140), (60, 120, 70), (30, 30, 30), (120, 80, 160)]
OUTFITS = [(255, 128, 36), (232, 64, 140), (120, 64, 200), (40, 160, 96), (30, 144, 255), (230, 57, 70),
           (255, 183, 3), (0, 170, 170), (140, 82, 255), (255, 99, 72), (46, 196, 182), (214, 40, 120),
           (60, 70, 90), (250, 240, 220)]
LEGS = [(46, 74, 140), (40, 40, 52), (90, 80, 70), (240, 214, 150), (70, 110, 90), (120, 60, 60), (60, 60, 90),
        (200, 200, 210)]
SHOES = [(28, 22, 30), (255, 255, 255), (230, 57, 70), (30, 144, 255), (255, 183, 3)]
METALS = [(170, 182, 204), (120, 200, 220), (236, 200, 90), (200, 130, 220), (250, 140, 80), (130, 220, 150)]
GLOWS = [(80, 240, 255), (120, 255, 140), (255, 90, 160), (255, 220, 70)]

NAMES = {
    "male": ["Aarav", "Rohan", "Kabir", "Arjun", "Vivek", "Sameer", "Kunal", "Nikhil", "Aditya", "Yash", "Ishaan",
             "Dev", "Karan", "Manav", "Tanmay", "Harsh", "Pranav", "Faizan", "Omkar", "Jasbir"],
    "female": ["Ananya", "Priya", "Neha", "Simran", "Riya", "Kavya", "Meera", "Isha", "Tanya", "Sana", "Pooja",
               "Nisha", "Aditi", "Zoya", "Diya", "Shruti", "Mahi", "Ira", "Lavanya", "Gurleen"],
}
ELDERS = {
    "male": ["Sharma Uncle", "Mehra Sir", "Nanaji", "Khanna Uncle", "Iyer Sir", "Bose Uncle", "Dadaji"],
    "female": ["Dadi", "Gupta Aunty", "Kapoor Ma'am", "Nani", "Joshi Aunty", "Reddy Ma'am"],
}
STYLES = {
    "male": ("spiky", "short", "sidepart", "curly", "afro", "mohawk", "cap", "topknot"),
    "female": ("ponytail", "long", "bob", "bun", "curly", "afro", "braid", "topknot"),
}
SPECIES = {
    "cat": {"fur": [(250, 165, 70), (130, 130, 145), (70, 66, 80)], "male": ["Billu", "Chiku"],
            "female": ["Minku", "Kitty Ma'am"]},
    "fox": {"fur": [(240, 120, 40), (215, 90, 50)], "male": ["Foxy Bhai", "Chaalu Fox"],
            "female": ["Lomdi Didi", "Foxy Ma'am"]},
    "panda": {"fur": [(246, 246, 246)], "male": ["Pandu", "Panda Sir"], "female": ["Pandi Didi", "Panda Ma'am"]},
    "bunny": {"fur": [(246, 236, 240), (205, 172, 150)], "male": ["Bunny Bhai", "Gajju"],
              "female": ["Bunny Didi", "Pinku"]},
    "owl": {"fur": [(140, 100, 70), (120, 90, 160)], "male": ["Professor Hoot"], "female": ["Hoot Ma'am"]},
    "monkey": {"fur": [(150, 95, 55)], "male": ["Mintu Monkey", "Bandar Bhaiya"], "female": ["Chunmun"]},
    "bear": {"fur": [(150, 100, 60), (96, 72, 60)], "male": ["Bhalu Bhai", "Bholu"], "female": ["Bhalu Didi"]},
}
ROBOT_NAMES = {"male": ["Robo Raju", "Bot Bhai", "Tinku Bot"], "female": ["Robo Rani", "Rina Bot"]}

# Bright themes: accent (chips, highlighted word, cards) and the two colours of the studio backdrop
THEMES = [
    {"name": "electric", "accent": (255, 214, 40), "sky": ((40, 20, 90), (255, 60, 140))},
    {"name": "mint", "accent": (60, 230, 170), "sky": ((10, 60, 80), (40, 160, 200))},
    {"name": "sunset", "accent": (255, 150, 50), "sky": ((90, 20, 60), (255, 120, 60))},
    {"name": "neon", "accent": (200, 140, 255), "sky": ((20, 10, 50), (110, 40, 200))},
    {"name": "lime", "accent": (180, 240, 70), "sky": ((20, 50, 40), (30, 140, 90))},
    {"name": "sky", "accent": (90, 210, 255), "sky": ((10, 30, 80), (60, 120, 230))},
    {"name": "candy", "accent": (255, 110, 180), "sky": ((60, 10, 60), (230, 60, 120))},
    {"name": "gold", "accent": (255, 200, 30), "sky": ((30, 30, 40), (90, 70, 160))},
]


def _light(color, k=.45):
    return tuple(int(v + (255 - v) * k) for v in color)


def _pick_name(rng, pool, used):
    free = [name for name in pool if name not in used] or [f"{pool[0]} {len(used) + 2}"]
    name = rng.choice(free)
    used.add(name)
    return name


def _clothes(rng, gender, used_tops):
    top = rng.choice([color for color in OUTFITS if color not in used_tops])
    used_tops.add(top)
    top2 = rng.choice([color for color in OUTFITS if color != top])
    outfits = ["tee", "hoodie", "shirt_tie", "jacket", "stripes", "kurta"]
    return {"top": top, "top2": top2, "outfit": rng.choice(outfits), "legs": rng.choice(LEGS),
            "shoes": rng.choice(SHOES), "scarf": rng.random() < .12}


def _human(rng, gender, elder, used_names, used_tops):
    look = {"kind": "human", "gender": gender, "elder": elder,
            "name": _pick_name(rng, (ELDERS if elder else NAMES)[gender], used_names),
            "skin": rng.choice(SKIN), "head": rng.choice(("round", "oval", "wide")),
            "eyes": rng.choice(("big", "big", "normal", "sleepy")), "iris": rng.choice(IRIS),
            "nose": rng.choice(("dot", "button", "long", "dot")), "lashes": gender == "female" and rng.random() < .7,
            "glasses": False, "glasses_style": rng.choice(("round", "square")), "moustache": False, "beard": False,
            "earrings": gender == "female" and rng.random() < .5, "bindi": gender == "female" and rng.random() < .25,
            "freckles": rng.random() < .2, "headphones": not elder and rng.random() < .15}
    look.update(_clothes(rng, gender, used_tops))
    look["cap_color"] = tuple(int(c * .6) for c in look["top"])
    if elder:
        look.update(hair_color=GREY, height=rng.uniform(.84, .92), width=rng.uniform(1.0, 1.25),
                    head_size=rng.uniform(1.0, 1.12), hair=rng.choice(("bald", "short")) if gender == "male" else "bun",
                    glasses=rng.random() < .7, moustache=gender == "male" and rng.random() < .6,
                    outfit="saree" if gender == "female" and rng.random() < .6 else look["outfit"],
                    eyes="normal", headphones=False)
    else:
        look.update(hair_color=rng.choice(HAIR), height=rng.uniform(.9, 1.05), width=rng.uniform(.86, 1.2),
                    head_size=rng.uniform(1.0, 1.28), hair=rng.choice(STYLES[gender]),
                    glasses=rng.random() < .25, beard=gender == "male" and rng.random() < .2)
    return look


def _animal(rng, gender, used_names, used_tops):
    species = rng.choice(list(SPECIES))
    fur = rng.choice(SPECIES[species]["fur"])
    look = {"kind": "animal", "species": species, "gender": gender, "elder": False,
            "name": _pick_name(rng, SPECIES[species][gender], used_names), "fur": fur,
            "fur2": (250, 250, 250) if species == "panda" else _light(fur, .55),
            "eyes": "big", "iris": rng.choice(IRIS), "lashes": gender == "female",
            "glasses": rng.random() < (.6 if species == "owl" else .15), "glasses_style": rng.choice(("round", "square")),
            "headphones": rng.random() < .15, "height": rng.uniform(.86, 1.0), "width": rng.uniform(.95, 1.25),
            "head_size": rng.uniform(1.15, 1.32)}
    look.update(_clothes(rng, gender, used_tops))
    if look["outfit"] == "kurta" and species in ("owl", "bunny"):
        look["outfit"] = "tee"
    return look


def _robot(rng, gender, used_names, used_tops):
    metal = rng.choice([color for color in METALS if color not in used_tops])
    used_tops.add(metal)
    return {"kind": "robot", "gender": gender, "elder": False, "name": _pick_name(rng, ROBOT_NAMES[gender], used_names),
            "top": metal, "glow": rng.choice(GLOWS), "height": rng.uniform(.95, 1.05), "width": rng.uniform(1.0, 1.15),
            "head_size": rng.uniform(1.05, 1.18)}


def _member(rng, role, gender, pillar, used_names, used_tops):
    roll = rng.random()
    robot_chance = {"guide": .5 if pillar == "ai_tech" else .15, "friend": .12}.get(role, 0)
    animal_chance = {"learner": .3, "guide": .3, "friend": .45}[role]
    if roll < robot_chance:
        return _robot(rng, gender, used_names, used_tops)
    if roll < robot_chance + animal_chance:
        return _animal(rng, gender, used_names, used_tops)
    elder = role == "guide" and rng.random() < .35
    return _human(rng, gender, elder, used_names, used_tops)


def generate(seed: int, pillar: str = "") -> dict:
    """{"looks": {role: look}, "theme": theme} for this episode."""
    rng = random.Random(seed)
    used_names, used_tops = set(), set()
    looks = {}
    for role in ROLES:
        looks[role] = _member(rng, role, rng.choice(("male", "female")), pillar, used_names, used_tops)
    return {"looks": looks, "theme": rng.choice(THEMES)}


def describe(cast: dict) -> str:
    """The cast as the script writer sees it. Gender matters: Hindi verbs change with it."""
    roles = {
        "learner": "has the problem or the wrong idea; relatable",
        "guide": "explains clearly and kindly, with a little wit",
        "friend": "optional third character who adds a funny reaction",
    }
    lines = []
    for role in ROLES:
        look = cast["looks"][role]
        gender = "male" if look["gender"] == "male" else "female"
        if look["kind"] == "robot":
            who = f"a friendly cartoon robot ({gender})"
        elif look["kind"] == "animal":
            who = f"a cheerful cartoon {look['species']} in clothes ({gender})"
        else:
            who = ("an older " if look["elder"] else "a young ") + ("man" if gender == "male" else "woman")
        lines.append(f"- {role}: {look['name']}, {who}; {roles[role]}")
    return "\n".join(lines)
