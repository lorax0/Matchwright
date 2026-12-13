"""Club cities, city coordinates and great-circle distances."""

from __future__ import annotations

import math
import unicodedata

EARTH_RADIUS_KM = 6371

CITY_COORDS = {
    "warszawa": (52.23, 21.01),
    "krakow": (50.06, 19.94),
    "poznan": (52.41, 16.93),
    "wroclaw": (51.11, 17.03),
    "gdansk": (54.35, 18.65),
    "gdynia": (54.52, 18.53),
    "lodz": (51.76, 19.46),
    "szczecin": (53.43, 14.55),
    "bialystok": (53.13, 23.16),
    "lublin": (51.25, 22.57),
    "katowice": (50.26, 19.02),
    "zabrze": (50.32, 18.79),
    "chorzow": (50.30, 18.95),
    "gliwice": (50.29, 18.67),
    "czestochowa": (50.81, 19.12),
    "kielce": (50.87, 20.63),
    "radom": (51.40, 21.15),
    "plock": (52.55, 19.70),
    "rzeszow": (50.04, 22.00),
    "mielec": (50.29, 21.42),
    "lubin": (51.40, 16.20),
    "bielsko-biala": (49.82, 19.05),
    "sosnowiec": (50.29, 19.10),
    "bydgoszcz": (53.12, 18.01),
    "torun": (53.01, 18.60),
    "olsztyn": (53.78, 20.49),
    "opole": (50.67, 17.93),
    "nieciecza": (50.04, 20.85),
    "grodzisk wielkopolski": (52.23, 16.37),
    "leczna": (51.30, 22.88),
    "niepolomice": (50.04, 20.22),
    "stalowa wola": (50.58, 22.05),
    "glogow": (51.66, 16.08),
    "tychy": (50.12, 18.99),
    "legnica": (51.21, 16.16),
    "pulawy": (51.42, 21.97),
    "zielona gora": (51.94, 15.51),
    "gorzow wielkopolski": (52.73, 15.24),
    "elblag": (54.16, 19.40),
    "koszalin": (54.19, 16.17),
    "nowy sacz": (49.62, 20.69),
    "pruszkow": (52.17, 20.81),
    "grudziadz": (53.48, 18.75),
    "jastrzebie-zdroj": (49.96, 18.59),
    "rybnik": (50.10, 18.55),
    "lomza": (53.18, 22.06),
    "siedlce": (52.17, 22.29),
    "kalisz": (51.76, 18.09),
    "suwalki": (54.10, 22.93),
    "chojnice": (53.70, 17.56),
    "swidnik": (51.22, 22.70),
    "zgorzelec": (51.15, 15.01),
    "jelenia gora": (50.90, 15.73),
    "walbrzych": (50.77, 16.28),
    "przemysl": (49.78, 22.77),
    "zamosc": (50.72, 23.25),
    "biala podlaska": (52.03, 23.12),
    "augustow": (53.84, 22.98),
    "slubice": (52.35, 14.56),
}


CLUB_CITIES = {
    "legia": "Warszawa",
    "polonia": "Warszawa",
    "znicz": "Pruszkow",
    "wisla": "Krakow",
    "cracovia": "Krakow",
    "hutnik": "Krakow",
    "lech": "Poznan",
    "warta": "Poznan",
    "rakow": "Czestochowa",
    "skra": "Czestochowa",
    "jagiellonia": "Bialystok",
    "pogon": "Szczecin",
    "gornik": "Zabrze",
    "piast": "Gliwice",
    "slask": "Wroclaw",
    "lechia": "Gdansk",
    "arka": "Gdynia",
    "korona": "Kielce",
    "radomiak": "Radom",
    "wisla plock": "Plock",
    "zaglebie": "Lubin",
    "stal": "Mielec",
    "motor": "Lublin",
    "widzew": "Lodz",
    "lks": "Lodz",
    "ruch": "Chorzow",
    "gks": "Katowice",
    "puszcza": "Niepolomice",
    "bruk-bet": "Nieciecza",
    "odra": "Opole",
    "chrobry": "Glogow",
    "resovia": "Rzeszow",
    "wigry": "Suwalki",
    "olimpia": "Grudziadz",
    "sandecja": "Nowy Sacz",
    "unia": "Tychy",
    "kotwica": "Koszalin",
    "avia": "Swidnik",
    "gwardia": "Koszalin",
    "zawisza": "Bydgoszcz",
    "chojniczanka": "Chojnice",
    "stomil": "Olsztyn",
}


def city_key(name: str) -> str:
    s = unicodedata.normalize("NFKD", str(name).replace("ł", "l").replace("Ł", "L"))
    return "".join(c for c in s if not unicodedata.combining(c)).strip().lower()


def km(a: tuple[float, float], b: tuple[float, float]) -> float:
    lat1, lon1, lat2, lon2 = map(math.radians, (*a, *b))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 2 * EARTH_RADIUS_KM * math.asin(math.sqrt(h))
