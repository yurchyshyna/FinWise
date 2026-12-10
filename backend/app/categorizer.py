"""Категоризація операцій за ключовими словами (спрощена, на правилах)."""

DEFAULT_CATEGORY = "Інші витрати"

RULES = {
    "Продукти": [
        "атб",
        "сільпо",
        "silpo",
        "novus",
        "новус",
        "варус",
        "метро кеш",
        "ашан",
        "супермаркет",
        "продукти",
    ],
    "Транспорт": [
        "uklon",
        "уклон",
        "bolt",
        "uber",
        "метро",
        "маршрутка",
        "укрзалізниця",
        "wog",
        "okko",
        "socar",
        "заправка",
        "паливо",
    ],
    "Кафе і ресторани": [
        "кафе",
        "ресторан",
        "kfc",
        "mcdonald",
        "макдональдз",
        "pizza",
        "піца",
        "coffee",
        "кава",
        "сушія",
        "sushi",
    ],
    "Комунальні послуги": [
        "київстар",
        "kyivstar",
        "vodafone",
        "lifecell",
        "інтернет",
        "комунальні",
        "електроенергія",
        "газ ",
        "водоканал",
    ],
    "Здоров'я": ["аптека", "подорожник", "анц", "клініка", "лікар", "медіцин"],
    "Розваги": ["netflix", "spotify", "кіно", "multiplex", "steam", "youtube", "театр"],
    "Одяг та покупки": [
        "rozetka",
        "розетка",
        "zara",
        "h&m",
        "comfy",
        "епіцентр",
        "olx",
        "allo",
    ],
}

# Ознаки переказів між власними рахунками: такі рядки не є витратами
TRANSFER_MARKERS = [
    "між своїми",
    "власний рахунок",
    "переказ на свою",
    "own transfer",
    "поповнення картки",
    "internal transfer",
]


def categorize(description: str) -> str:
    text = description.lower()
    for category, words in RULES.items():
        if any(w in text for w in words):
            return category
    return DEFAULT_CATEGORY


def is_own_transfer(description: str) -> bool:
    text = description.lower()
    return any(m in text for m in TRANSFER_MARKERS)
