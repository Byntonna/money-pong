from dataclasses import dataclass
import random

from config import (
    BLUE_PLAYER,
    BRASS_DARK,
    GOLD,
    GREEN_CASH,
    ORANGE_FIRE,
    PURPLE_CARD,
    RED_HOT,
)


@dataclass(frozen=True)
class CardDef:
    id: str
    title: str
    subtitle: str
    description: str
    color: tuple[int, int, int]
    max_stacks: int
    suit: str = "♠"


CARD_CATALOG: tuple[CardDef, ...] = (
    CardDef(
        id="offshore",
        title="Оффшор",
        subtitle="Защита",
        description="3 золотых слитка за твоими воротами отбивают мяч. Повторный выбор чинит щиты.",
        color=BRASS_DARK,
        max_stacks=4,
        suit="♦",
    ),
    CardDef(
        id="inflation",
        title="Инфляция",
        subtitle="Хаос",
        description="В каждом розыгрыше вылетает быстрый мяч «Кредит» (от 500₽).",
        color=ORANGE_FIRE,
        max_stacks=2,
        suit="♣",
    ),
    CardDef(
        id="tax_zone",
        title="Налоговая",
        subtitle="Ловушка",
        description="По центру патрулирует зона: сбивает траекторию мяча и сжигает 30% банка.",
        color=RED_HOT,
        max_stacks=2,
        suit="♥",
    ),
    CardDef(
        id="long_ruble",
        title="Длинный рубль",
        subtitle="Риск",
        description="Твоя ракетка длиннее на 35%, но содержание стоит 150₽/сек в розыгрыше.",
        color=BLUE_PLAYER,
        max_stacks=2,
        suit="♠",
    ),
    CardDef(
        id="insider",
        title="Инсайд",
        subtitle="Тактика",
        description="Показывает меловую линию предсказания полёта мяча с отскоками от стен.",
        color=PURPLE_CARD,
        max_stacks=1,
        suit="♣",
    ),
    CardDef(
        id="cashback",
        title="Кэшбэк",
        subtitle="Профит",
        description="+200₽ на счёт за каждый отбитый мяч и ускоренная перезарядка смэша (-25%).",
        color=GREEN_CASH,
        max_stacks=3,
        suit="♦",
    ),
)

CARD_BY_ID: dict[str, CardDef] = {card.id: card for card in CARD_CATALOG}


def draw_card_choices(
    owned_counts: dict[str, int],
    k: int = 3,
    rng: random.Random | None = None,
    damaged_shields: bool = False,
) -> list[CardDef]:
    """Выбирает k различных доступных карточек с учётом лимита стаков."""
    r = rng if rng is not None else random
    available = [
        card
        for card in CARD_CATALOG
        if owned_counts.get(card.id, 0) < card.max_stacks
        or (card.id == "offshore" and damaged_shields)
    ]
    if len(available) < k:
        available = list(CARD_CATALOG)
    return r.sample(available, min(k, len(available)))


CARD_BADGE_LABELS: dict[str, str] = {
    "offshore": "ОФ",
    "inflation": "ИН",
    "tax_zone": "НЛ",
    "long_ruble": "ДР",
    "insider": "ИС",
    "cashback": "КБ",
}

CARD_TAG_COLORS: dict[str, tuple[int, int, int]] = {
    card.id: card.color for card in CARD_CATALOG
}
CARD_TAG_COLORS.setdefault("default", GOLD)
