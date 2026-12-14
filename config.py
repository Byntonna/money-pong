from pathlib import Path

import pygame

# Экран и тайминг
WIDTH = 960
HEIGHT = 600
FPS = 60
HUD_HEIGHT = 72

# Экономика
START_CAPITAL = 15_000
WIN_CAPITAL = 60_000
BASE_POT = 1_000
CREDIT_BASE_POT = 500
MAX_RALLY_POT = 8_000
MAX_CREDIT_POT = 3_000
LONG_RUBLE_UPKEEP_PER_SEC = 150
CASHBACK_BASE = 200

# Физика
PADDLE_WIDTH = 20
PADDLE_HEIGHT = 88
PADDLE_SPEED = 460.0
PADDLE_MARGIN = 26

BALL_RADIUS = 24
CREDIT_BALL_RADIUS = 15
BALL_SPEED = 360.0
BASE_BALL_SPEED = 360.0
MAX_BALL_SPEED = 940.0

SMASH_LUNGE_PX = 20
SMASH_DURATION = 0.16
SMASH_COOLDOWN = 0.75
HITSTOP_SMASH = 0.055
SERVE_DELAY = 0.85

# Ассеты
ASSET_DIR = Path(__file__).resolve().parent / "assets"
MUSIC_DIR = ASSET_DIR / "music"
SOUND_DIR = ASSET_DIR / "sounds"
PADDLE_IMAGE = ASSET_DIR / "paddle.png"
BALL_IMAGE = ASSET_DIR / "ball.png"
MUSIC_END_EVENT = pygame.USEREVENT + 1

# Палитра Balatro: покерное сукно, красное дерево, латунь и бумага игральных карт
FELT_DARK = (16, 46, 33)
FELT_BASE = (22, 63, 45)
FELT_LIGHT = (28, 78, 56)
FELT_LINE = (54, 108, 82)
SHADOW_FELT = (9, 27, 19)

WOOD_DARK = (27, 20, 17)
WOOD_MID = (44, 32, 26)
WOOD_LIGHT = (68, 50, 39)

BRASS = (212, 168, 79)
BRASS_DARK = (146, 110, 44)
BRASS_LIGHT = (244, 212, 128)

PAPER = (244, 236, 218)
PAPER_SHADE = (224, 212, 186)
INK_DARK = (26, 22, 20)
INK_MUTED = (102, 92, 80)

# Совместимые алиасы и акценты мастей/фишек
BG_DARK = FELT_BASE
BG_PANEL = WOOD_DARK
BG_CARD = PAPER
HUD_BG = WOOD_DARK
FIELD_LINE = FELT_LINE
BORDER_SUBTLE = BRASS_DARK

TEXT_LIGHT = PAPER
TEXT_MUTED = (188, 176, 152)

GOLD = (234, 180, 52)
GREEN_CASH = (46, 164, 96)
RED_HOT = (206, 54, 54)
BLUE_PLAYER = (48, 122, 204)
BOT_CRIMSON = (204, 52, 58)
ORANGE_FIRE = (228, 112, 42)
PURPLE_CARD = (128, 66, 164)
CYAN_INFO = (238, 220, 158)

_FONT_CACHE: dict[tuple[str, int, bool], pygame.font.Font] = {}
FONT_BODY = "dejavusans,notosans,freesans,arial"
FONT_MONO = "notosansmono,dejavusans,freesans"
FONT_SERIF = "dejavuserif,dejavusans,freesans"


def _cached_font(family: str, size: int, bold: bool = False) -> pygame.font.Font:
    key = (family, size, bold)
    font = _FONT_CACHE.get(key)
    if font is None:
        if not pygame.font.get_init():
            pygame.font.init()
        font = pygame.font.SysFont(family, size, bold=bold)
        _FONT_CACHE[key] = font
    return font


def get_font(size: int, bold: bool = False) -> pygame.font.Font:
    return _cached_font(FONT_BODY, size, bold)


def get_mono_font(size: int, bold: bool = True) -> pygame.font.Font:
    return _cached_font(FONT_MONO, size, bold)


def get_serif_font(size: int, bold: bool = True) -> pygame.font.Font:
    return _cached_font(FONT_SERIF, size, bold)


def load_image(path: Path | str, size: tuple[int, int]) -> pygame.Surface | None:
    """Загружает PNG и масштабирует под размер хитбокса, либо возвращает None."""
    p = Path(path)
    if not p.exists():
        return None
    image = pygame.image.load(str(p))
    if pygame.display.get_surface() is not None:
        image = image.convert_alpha()
    return pygame.transform.smoothscale(image, size)


def tint_surface(surface: pygame.Surface, color: tuple[int, int, int]) -> pygame.Surface:
    """Создаёт тонированную копию спрайта, сохраняя альфа-канал."""
    tinted = surface.copy()
    tinted.fill((color[0], color[1], color[2], 255), special_flags=pygame.BLEND_RGBA_MULT)
    return tinted


def recolor_banknotes_crimson(surface: pygame.Surface) -> pygame.Surface:
    """Перекрашивает зелёную пачку купюр в бордово-красную с золотой резинкой для Банкира."""
    w, h = surface.get_size()
    out = pygame.Surface((w, h), pygame.SRCALPHA)
    for y in range(h):
        for x in range(w):
            r, g, b, a = surface.get_at((x, y))
            if a == 0:
                continue
            if r > g + 35 and r > b + 35:
                nr = min(255, int(r * 1.05))
                ng = min(255, int(r * 0.82))
                nb = min(255, int(b * 0.55 + 32))
            elif g >= r and g >= b:
                nr = min(255, int(g * 1.12))
                ng = min(255, int(r * 0.72))
                nb = min(255, int(b * 0.75))
            else:
                nr, ng, nb = r, g, b
            out.set_at((x, y), (nr, ng, nb, a))
    return out


def format_rub(amount: int | float) -> str:
    """Форматирует сумму в рублях с пробелами-разделителями разрядов."""
    val = int(round(amount))
    sign = "-" if val < 0 else ""
    digits = f"{abs(val):,}".replace(",", " ")
    return f"{sign}{digits}₽"


def wrap_text(font: pygame.font.Font, text: str, max_width: int) -> list[str]:
    """Разбивает текст по словам так, чтобы каждая строка помещалась в max_width."""
    words = text.split()
    if not words:
        return []
    lines: list[str] = []
    current = words[0]
    for word in words[1:]:
        candidate = f"{current} {word}"
        if font.size(candidate)[0] <= max_width:
            current = candidate
        else:
            lines.append(current)
            current = word
    lines.append(current)
    return lines
