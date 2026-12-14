import math
import sys
from pathlib import Path
import random

import pygame

# --- Настройки игры ---
WIDTH, HEIGHT = 800, 600
FPS = 60
TOP_BAR = 50

PADDLE_WIDTH, PADDLE_HEIGHT = 20, 90
PADDLE_SPEED = 7.0
BOT_SPEED = 4.4

BALL_RADIUS = 22
CREDIT_RADIUS = 14
BALL_SPEED = 5.5
MAX_BALL_SPEED = 11.5

SMASH_FRAMES = 10
SMASH_COOLDOWN = 45
SMASH_SHIFT = 16
SERVE_FRAMES = 45

START_CAPITAL = 15_000
WIN_CAPITAL = 60_000
BASE_POT = 1_000
MAX_POT = 8_000
MAX_CREDIT_POT = 3_000

BG_COLOR = (0, 0, 0)
BAR_COLOR = (0, 0, 0)
WHITE = (255, 255, 255)
GRAY = (200, 200, 200)
GOLD = (255, 215, 0)
BLUE = (0, 120, 255)
RED = (220, 40, 40)
GREEN = (0, 180, 70)

def resource_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    return Path(__file__).resolve().parent

ASSET_DIR = resource_dir() / "assets"
PADDLE_IMAGE = ASSET_DIR / "paddle.png"
BALL_IMAGE = ASSET_DIR / "ball.png"
BG_IMAGE = ASSET_DIR / "bg.jpg"

CARDS = [
    {"id": "offshore", "title": "Оффшор", "desc": "3 золотых блока за воротами отбивают мяч (1 удар каждый).", "color": GOLD},
    {"id": "tax", "title": "Налоговая", "desc": "Красный блок в центре сбивает мяч и режет 30% банка.", "color": RED},
    {"id": "long_ruble", "title": "Длинный рубль", "desc": "Ракетка длиннее на 35%, но стоит 150 руб. в секунду.", "color": BLUE},
    {"id": "cashback", "title": "Кэшбэк", "desc": "+200 руб. на счёт за каждый отбитый мяч.", "color": GREEN},
    {"id": "inflation", "title": "Инфляция", "desc": "В каждом розыгрыше появляется второй мяч «Кредит» (от 500 руб.).", "color": GOLD},
]


def load_image(path, size):
    """Загружает PNG и масштабирует под нужный размер (или возвращает None)."""
    if not Path(path).exists():
        return None
    img = pygame.image.load(str(path))
    if pygame.display.get_surface() is not None:
        img = img.convert_alpha()
    return pygame.transform.smoothscale(img, size)


def format_rub(value):
    return f"{int(value):,}".replace(",", " ") + " руб."


def make_font(size, bold=False):
    return pygame.font.SysFont(None, size, bold=bold)


def draw_wrapped(screen, font, text, x, y, max_w, color, line_h=20):
    """Простой перенос длинной строки по словам."""
    line = ""
    for word in text.split():
        test = f"{line} {word}".strip()
        if font.size(test)[0] <= max_w:
            line = test
        else:
            screen.blit(font.render(line, True, color), (x, y))
            y += line_h
            line = word
    if line:
        screen.blit(font.render(line, True, color), (x, y))


class Paddle:
    def __init__(self, x, y, side, raw_image=None):
        self.base_x = x
        self.side = side
        self.raw_image = raw_image
        self.image = pygame.transform.smoothscale(raw_image, (PADDLE_WIDTH, PADDLE_HEIGHT)) if raw_image else None
        self.rect = pygame.Rect(x, y, PADDLE_WIDTH, PADDLE_HEIGHT)
        self.smash_frames = 0
        self.cooldown = 0

    def move_player(self, keys):
        if self.side != "left":
            return
        if keys[pygame.K_w] or keys[pygame.K_UP]:
            self.rect.y -= int(PADDLE_SPEED)
        if keys[pygame.K_s] or keys[pygame.K_DOWN]:
            self.rect.y += int(PADDLE_SPEED)
        self.rect.y = max(TOP_BAR, min(self.rect.y, HEIGHT - self.rect.height))

    def trigger_smash(self):
        if self.cooldown == 0 and self.smash_frames == 0:
            self.smash_frames = SMASH_FRAMES
            self.cooldown = SMASH_COOLDOWN
            return True
        return False

    def update(self):
        if self.smash_frames > 0:
            self.smash_frames -= 1
            shift = SMASH_SHIFT if self.side == "left" else -SMASH_SHIFT
            self.rect.x = self.base_x + shift
        else:
            self.rect.x = self.base_x
        if self.cooldown > 0:
            self.cooldown -= 1

    def set_height(self, new_h):
        cy = self.rect.centery
        self.rect.height = max(50, min(200, int(new_h)))
        self.rect.y = max(TOP_BAR, min(cy - self.rect.height // 2, HEIGHT - self.rect.height))
        if self.raw_image is not None:
            self.image = pygame.transform.smoothscale(self.raw_image, (self.rect.width, self.rect.height))

    def draw(self, screen):
        if self.side == "left" and self.image is not None:
            screen.blit(self.image, self.rect)
        else:
            color = BLUE if self.side == "left" else RED
            pygame.draw.rect(screen, color, self.rect, border_radius=4)
        if self.smash_frames > 0:
            pygame.draw.rect(screen, GOLD, self.rect.inflate(4, 4), width=2, border_radius=5)


class Ball:
    def __init__(self, x, y, vx, vy, radius, pot, image=None, is_credit=False):
        self.x = float(x)
        self.y = float(y)
        self.vx = float(vx)
        self.vy = float(vy)
        self.radius = radius
        self.pot = pot
        self.is_credit = is_credit
        self.is_smashed = False
        self.serve_frames = SERVE_FRAMES
        self.image = image
        self.rect = pygame.Rect(int(x - radius), int(y - radius), radius * 2, radius * 2)

    def update(self):
        if self.serve_frames > 0:
            self.serve_frames -= 1
            return
        self.x += self.vx
        self.y += self.vy
        if self.y - self.radius <= TOP_BAR:
            self.y = float(TOP_BAR + self.radius)
            self.vy = abs(self.vy)
        elif self.y + self.radius >= HEIGHT:
            self.y = float(HEIGHT - self.radius)
            self.vy = -abs(self.vy)
        self.rect.center = (int(self.x), int(self.y))

    def bounce_paddle(self, paddle):
        """Отскок от ракетки. Возвращает (был_удар, был_смэш)."""
        if self.serve_frames > 0:
            return False, False
        if (paddle.side == "left" and self.vx >= 0) or (paddle.side == "right" and self.vx <= 0):
            return False, False
        if not self.rect.colliderect(paddle.rect):
            return False, False

        self.x = float(paddle.rect.right + self.radius if paddle.side == "left" else paddle.rect.left - self.radius)
        direction = 1.0 if paddle.side == "left" else -1.0
        offset = max(-1.0, min(1.0, (self.y - paddle.rect.centery) / (paddle.rect.height / 2)))
        angle = offset * math.radians(48)

        was_smash = paddle.smash_frames > 0
        speed = min(MAX_BALL_SPEED, math.hypot(self.vx, self.vy) * (1.30 if was_smash else 1.07))
        self.vx = direction * speed * math.cos(angle)
        self.vy = speed * math.sin(angle)

        cap = MAX_CREDIT_POT if self.is_credit else MAX_POT
        if was_smash:
            self.pot = min(cap, self.pot * 2)
            self.is_smashed = True
        else:
            self.pot = min(cap, self.pot + (150 if self.is_credit else 350))
            self.is_smashed = False

        self.rect.center = (int(self.x), int(self.y))
        return True, was_smash

    def draw(self, screen, font):
        pos = (int(self.x), int(self.y))
        if self.image is not None:
            screen.blit(self.image, self.rect)
        else:
            pygame.draw.circle(screen, GOLD if self.is_credit else RED, pos, self.radius)
        if self.is_smashed or self.is_credit:
            pygame.draw.circle(screen, GOLD, pos, self.radius + 2, width=2)

        label = font.render(format_rub(self.pot), True, GOLD if self.pot >= 3000 else WHITE)
        lx = int(self.x - label.get_width() // 2)
        ly = int(self.y - self.radius - 22)
        pygame.draw.rect(screen, BAR_COLOR, (lx - 4, ly - 2, label.get_width() + 8, label.get_height() + 4))
        screen.blit(label, (lx, ly))


class TaxZone:
    def __init__(self):
        self.rect = pygame.Rect(WIDTH // 2 - 25, TOP_BAR + 40, 50, 90)
        self.vy = 2.2
        self.cooldown = 0

    def update(self):
        self.rect.y += int(round(self.vy))
        if self.rect.top <= TOP_BAR + 10:
            self.vy = abs(self.vy)
        elif self.rect.bottom >= HEIGHT - 10:
            self.vy = -abs(self.vy)
        if self.cooldown > 0:
            self.cooldown -= 1

    def check_ball(self, ball):
        if self.cooldown > 0 or ball.serve_frames > 0 or not self.rect.colliderect(ball.rect):
            return False
        self.cooldown = 20
        ball.pot = max(100, int(ball.pot * 0.7 // 50 * 50))
        ball.vy = random.choice([-1, 1]) * max(2.0, abs(ball.vy))
        return True

    def draw(self, screen, font):
        pygame.draw.rect(screen, (110, 35, 45), self.rect, border_radius=6)
        pygame.draw.rect(screen, RED, self.rect, width=2, border_radius=6)
        t = font.render("-30%", True, GOLD)
        screen.blit(t, (self.rect.centerx - t.get_width() // 2, self.rect.centery - t.get_height() // 2))


class BotAI:
    def __init__(self):
        self.aim_error = 0
        self.will_smash = False

    def on_player_hit(self):
        self.aim_error = random.randint(-55, 55)
        self.will_smash = random.random() < 0.15

    def update(self, paddle, balls):
        incoming = [b for b in balls if b.vx > 0 and b.serve_frames == 0]
        if incoming:
            target_ball = min(incoming, key=lambda b: paddle.base_x - b.x)
            if target_ball.x > WIDTH * 0.45:
                goal_y = target_ball.y + self.aim_error
                speed = BOT_SPEED
            else:
                goal_y = (TOP_BAR + HEIGHT) / 2
                speed = BOT_SPEED * 0.5

            if self.will_smash and 0 <= paddle.rect.left - target_ball.rect.right <= 25:
                if abs(target_ball.y - paddle.rect.centery) <= paddle.rect.height * 0.5:
                    paddle.trigger_smash()
                    self.will_smash = False
        else:
            goal_y = (TOP_BAR + HEIGHT) / 2
            speed = BOT_SPEED * 0.5

        diff = goal_y - paddle.rect.centery
        if abs(diff) > 6:
            paddle.rect.y += int(speed if diff > 0 else -speed)
        paddle.rect.y = max(TOP_BAR, min(paddle.rect.y, HEIGHT - paddle.rect.height))


class Game:
    def __init__(self, screen):
        self.screen = screen
        self.raw_paddle = load_image(PADDLE_IMAGE, (PADDLE_WIDTH, PADDLE_HEIGHT))
        self.ball_img = load_image(BALL_IMAGE, (BALL_RADIUS * 2, BALL_RADIUS * 2))
        self.credit_img = load_image(BALL_IMAGE, (CREDIT_RADIUS * 2, CREDIT_RADIUS * 2))
        self.bg_img = load_image(BG_IMAGE, (WIDTH, HEIGHT - TOP_BAR))

        self.font_sm = make_font(20)
        self.font_md = make_font(24, bold=True)
        self.font_lg = make_font(38, bold=True)

        self.state = "title"
        self.running = True
        self.player = Paddle(20, (TOP_BAR + HEIGHT - PADDLE_HEIGHT) // 2, "left", self.raw_paddle)
        self.bot = Paddle(WIDTH - 20 - PADDLE_WIDTH, (TOP_BAR + HEIGHT - PADDLE_HEIGHT) // 2, "right")
        self.bot_ai = BotAI()

        self.player_cap = START_CAPITAL
        self.bot_cap = START_CAPITAL
        self.player_cards = {}
        self.bot_cards = {}
        self.shields = {"left": [], "right": []}
        self.tax_zones = []
        self.balls = []
        self.card_choices = []
        self.card_rects = []
        self.banner = ""
        self.banner_frames = 0
        self.upkeep_acc = {"left": 0.0, "right": 0.0}
        self.winner = ""
        self.reset_match()

    def reset_match(self):
        self.player_cap = START_CAPITAL
        self.bot_cap = START_CAPITAL
        self.player_cards.clear()
        self.bot_cards.clear()
        self.shields = {"left": [], "right": []}
        self.tax_zones.clear()
        self.upkeep_acc = {"left": 0.0, "right": 0.0}
        self.player.set_height(PADDLE_HEIGHT)
        self.bot.set_height(PADDLE_HEIGHT)
        self.banner = ""
        self.banner_frames = 0
        self.winner = ""
        self.spawn_balls(to_right=True)

    def spawn_balls(self, to_right=True):
        self.balls.clear()
        vx = BALL_SPEED if to_right else -BALL_SPEED
        vy = random.choice([-1, 1]) * random.uniform(2.0, 3.5)
        self.balls.append(Ball(WIDTH // 2, (TOP_BAR + HEIGHT) // 2, vx, vy, BALL_RADIUS, BASE_POT, self.ball_img))

        credits_count = self.player_cards.get("inflation", 0) + self.bot_cards.get("inflation", 0)
        for i in range(credits_count):
            cvx = (-BALL_SPEED if i % 2 == 0 else BALL_SPEED) * 1.15
            cvy = random.choice([-1, 1]) * 3.0
            self.balls.append(
                Ball(WIDTH // 2, (TOP_BAR + HEIGHT) // 2 + (-60 if i % 2 == 0 else 60), cvx, cvy, CREDIT_RADIUS, 500, self.credit_img, is_credit=True)
            )
        self.bot_ai.on_player_hit()

    def apply_card(self, side, card):
        cards = self.player_cards if side == "left" else self.bot_cards
        paddle = self.player if side == "left" else self.bot
        cards[card["id"]] = cards.get(card["id"], 0) + 1

        if card["id"] == "offshore":
            x = 5 if side == "left" else WIDTH - 13
            slot = (HEIGHT - TOP_BAR) // 3
            self.shields[side] = [pygame.Rect(x, TOP_BAR + i * slot + 25, 8, slot - 50) for i in range(3)]
        elif card["id"] == "tax" and len(self.tax_zones) < 2:
            self.tax_zones.append(TaxZone())
        elif card["id"] == "long_ruble":
            paddle.set_height(paddle.rect.height * 1.35)

    def pick_player_card(self, index):
        if self.state != "choose_card" or not (0 <= index < len(self.card_choices)):
            return
        card = self.card_choices[index]
        self.apply_card("left", card)
        self.banner = f"Ты взял: «{card['title']}»"
        self.banner_frames = 120
        self.spawn_balls(to_right=True)
        self.state = "playing"

    def score_goal(self, ball, scorer):
        if scorer == "left":
            self.player_cap += ball.pot
            self.bot_cap = max(0, self.bot_cap - ball.pot)
        else:
            self.bot_cap += ball.pot
            self.player_cap = max(0, self.player_cap - ball.pot)

        if self.player_cap >= WIN_CAPITAL or self.bot_cap <= 0:
            self.winner = "player"
            self.state = "game_over"
            return
        if self.bot_cap >= WIN_CAPITAL or self.player_cap <= 0:
            self.winner = "bot"
            self.state = "game_over"
            return

        if ball.is_credit:
            return

        if scorer == "right":
            self.card_choices = random.sample(CARDS, 3)
            self.state = "choose_card"
        else:
            picked = random.choice(random.sample(CARDS, 3))
            self.apply_card("right", picked)
            self.banner = f"Бот взял: «{picked['title']}»"
            self.banner_frames = 120
            self.spawn_balls(to_right=False)

    def handle_event(self, event):
        if event.type == pygame.QUIT:
            self.running = False
        elif event.type == pygame.KEYDOWN:
            if self.state == "title" and event.key in (pygame.K_SPACE, pygame.K_RETURN):
                self.reset_match()
                self.state = "playing"
            elif self.state == "game_over" and event.key in (pygame.K_SPACE, pygame.K_RETURN):
                self.reset_match()
                self.state = "playing"
            elif self.state == "playing" and event.key == pygame.K_SPACE:
                self.player.trigger_smash()
            elif self.state == "choose_card":
                if event.key in (pygame.K_1, pygame.K_2, pygame.K_3):
                    self.pick_player_card(event.key - pygame.K_1)
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and self.state == "choose_card":
            for i, rect in enumerate(self.card_rects):
                if rect.collidepoint(event.pos):
                    self.pick_player_card(i)
                    break

    def update(self):
        if self.banner_frames > 0:
            self.banner_frames -= 1
        if self.state != "playing":
            return

        keys = pygame.key.get_pressed()
        self.player.move_player(keys)
        self.player.update()
        self.bot_ai.update(self.bot, self.balls)
        self.bot.update()
        for tz in self.tax_zones:
            tz.update()

        # Аренда за «Длинный рубль» (150₽/сек), пока мяч в игре
        if any(b.serve_frames == 0 for b in self.balls):
            for side, cards in (("left", self.player_cards), ("right", self.bot_cards)):
                stacks = cards.get("long_ruble", 0)
                if stacks > 0:
                    self.upkeep_acc[side] += (150.0 * stacks) / FPS
                    if self.upkeep_acc[side] >= 1.0:
                        cost = int(self.upkeep_acc[side])
                        self.upkeep_acc[side] -= cost
                        if side == "left":
                            self.player_cap = max(0, self.player_cap - cost)
                        else:
                            self.bot_cap = max(0, self.bot_cap - cost)
            if self.player_cap <= 0 or self.bot_cap <= 0:
                self.winner = "bot" if self.player_cap <= 0 else "player"
                self.state = "game_over"
                return

        for ball in list(self.balls):
            ball.update()
            for side, paddle in (("left", self.player), ("right", self.bot)):
                hit, _ = ball.bounce_paddle(paddle)
                if hit:
                    cb = (self.player_cards if side == "left" else self.bot_cards).get("cashback", 0)
                    if cb > 0:
                        if side == "left":
                            self.player_cap += 200 * cb
                        else:
                            self.bot_cap += 200 * cb
                    if side == "left":
                        self.bot_ai.on_player_hit()

            for side in ("left", "right"):
                for block in list(self.shields[side]):
                    if block.colliderect(ball.rect):
                        ball.vx = abs(ball.vx) if side == "left" else -abs(ball.vx)
                        self.shields[side].remove(block)
                        break

            for tz in self.tax_zones:
                tz.check_ball(ball)

            if ball.x + ball.radius < 0:
                if ball in self.balls:
                    self.balls.remove(ball)
                self.score_goal(ball, "right")
                if self.state != "playing":
                    return
            elif ball.x - ball.radius > WIDTH:
                if ball in self.balls:
                    self.balls.remove(ball)
                self.score_goal(ball, "left")
                if self.state != "playing":
                    return

    def draw(self):
        self.screen.fill(BG_COLOR)
        if self.bg_img is not None:
            self.screen.blit(self.bg_img, (0, TOP_BAR))
        pygame.draw.line(self.screen, GRAY, (WIDTH // 2, TOP_BAR), (WIDTH // 2, HEIGHT), 2)

        for tz in self.tax_zones:
            tz.draw(self.screen, self.font_sm)
        for side in ("left", "right"):
            for block in self.shields[side]:
                pygame.draw.rect(self.screen, GOLD, block, border_radius=3)

        self.player.draw(self.screen)
        self.bot.draw(self.screen)
        for ball in self.balls:
            ball.draw(self.screen, self.font_sm)

        # Верхняя панель счёта
        pygame.draw.rect(self.screen, BAR_COLOR, (0, 0, WIDTH, TOP_BAR))
        pygame.draw.line(self.screen, WHITE, (0, TOP_BAR), (WIDTH, TOP_BAR), 2)
        main_pot = next((b.pot for b in self.balls if not b.is_credit), BASE_POT)
        p_txt = self.font_md.render(f"Ты: {format_rub(self.player_cap)}", True, BLUE)
        c_txt = self.font_md.render(f"Банк: {format_rub(main_pot)}  (цель {format_rub(WIN_CAPITAL)})", True, GOLD)
        b_txt = self.font_md.render(f"Бот: {format_rub(self.bot_cap)}", True, RED)
        self.screen.blit(p_txt, (16, 15))
        self.screen.blit(c_txt, (WIDTH // 2 - c_txt.get_width() // 2, 15))
        self.screen.blit(b_txt, (WIDTH - 16 - b_txt.get_width(), 15))

        if self.banner_frames > 0 and self.banner:
            bs = self.font_md.render(self.banner, True, GOLD)
            bx = WIDTH // 2 - bs.get_width() // 2
            pygame.draw.rect(self.screen, BAR_COLOR, (bx - 8, TOP_BAR + 6, bs.get_width() + 16, bs.get_height() + 8))
            self.screen.blit(bs, (bx, TOP_BAR + 10))

        hint = self.font_sm.render("W/S или стрелки - движение  |  Пробел - смэш (x2)", True, WHITE)
        hx = WIDTH // 2 - hint.get_width() // 2
        pygame.draw.rect(self.screen, BAR_COLOR, (hx - 8, HEIGHT - 28, hint.get_width() + 16, hint.get_height() + 6))
        self.screen.blit(hint, (hx, HEIGHT - 25))

        if self.state == "title":
            self._draw_center_box("ПИНГ-ПОНГ НА БАБКИ", GOLD, [
                f"Старт: {format_rub(START_CAPITAL)}. Накопи {format_rub(WIN_CAPITAL)} или разори бота.",
                "Пробел — смэш (удваивает банк мяча).",
                "После гола проигравший берёт 1 из 3 карточек.",
            ], "Нажми Пробел чтобы начать", show_ball=True)
        elif self.state == "choose_card":
            self._draw_cards()
        elif self.state == "game_over":
            title = "ПОБЕДА!" if self.winner == "player" else "БАНКРОТ!"
            color = GREEN if self.winner == "player" else RED
            self._draw_center_box(title, color, [
                f"Твой капитал: {format_rub(self.player_cap)}",
                f"Капитал бота: {format_rub(self.bot_cap)}",
            ], "Нажми Пробел чтобы сыграть снова")

    def _draw_center_box(self, title, color, lines, footer, show_ball=False):
        box = pygame.Rect(WIDTH // 2 - 270, HEIGHT // 2 - 150, 540, 300)
        pygame.draw.rect(self.screen, BAR_COLOR, box, border_radius=12)
        pygame.draw.rect(self.screen, color, box, width=2, border_radius=12)
        y = box.y + 22
        if show_ball and self.ball_img is not None:
            self.screen.blit(self.ball_img, (WIDTH // 2 - BALL_RADIUS, y))
            y += BALL_RADIUS * 2 + 12
        ts = self.font_lg.render(title, True, color)
        self.screen.blit(ts, (WIDTH // 2 - ts.get_width() // 2, y))
        y += 48
        for line in lines:
            ls = self.font_sm.render(line, True, WHITE)
            self.screen.blit(ls, (WIDTH // 2 - ls.get_width() // 2, y))
            y += 26
        fs = self.font_md.render(footer, True, GREEN)
        self.screen.blit(fs, (WIDTH // 2 - fs.get_width() // 2, box.bottom - 42))

    def _draw_cards(self):
        panel = pygame.Rect(WIDTH // 2 - 355, 96, 710, 315)
        pygame.draw.rect(self.screen, BG_COLOR, panel, border_radius=12)
        pygame.draw.rect(self.screen, GRAY, panel, width=2, border_radius=12)

        title = self.font_lg.render("Выбери карточку (1, 2, 3 или клик)", True, GOLD)
        self.screen.blit(title, (WIDTH // 2 - title.get_width() // 2, 114))
        self.card_rects = []
        w, h, gap = 210, 210, 20
        start_x = WIDTH // 2 - (3 * w + 2 * gap) // 2
        for i, card in enumerate(self.card_choices):
            rect = pygame.Rect(start_x + i * (w + gap), 175, w, h)
            self.card_rects.append(rect)
            pygame.draw.rect(self.screen, BAR_COLOR, rect, border_radius=10)
            pygame.draw.rect(self.screen, card["color"], rect, width=2, border_radius=10)
            head = self.font_md.render(f"{i + 1}. {card['title']}", True, card["color"])
            self.screen.blit(head, (rect.x + 14, rect.y + 18))
            draw_wrapped(self.screen, self.font_sm, card["desc"], rect.x + 14, rect.y + 62, w - 28, WHITE)


def main():
    pygame.init()
    screen = pygame.display.set_mode((WIDTH, HEIGHT))
    pygame.display.set_caption("Пинг-понг на бабки")
    clock = pygame.time.Clock()
    game = Game(screen)

    while game.running:
        for event in pygame.event.get():
            game.handle_event(event)
        game.update()
        game.draw()
        pygame.display.flip()
        clock.tick(FPS)

    pygame.quit()


if __name__ == "__main__":
    main()
