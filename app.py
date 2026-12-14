import math
import random

import pygame

from cards import CARD_BADGE_LABELS, CARD_BY_ID, CardDef, draw_card_choices
from config import (
    BALL_IMAGE,
    BALL_RADIUS,
    BALL_SPEED,
    BASE_BALL_SPEED,
    BASE_POT,
    BLUE_PLAYER,
    BOT_CRIMSON,
    BRASS,
    BRASS_DARK,
    BRASS_LIGHT,
    CASHBACK_BASE,
    CREDIT_BALL_RADIUS,
    CREDIT_BASE_POT,
    CYAN_INFO,
    FELT_BASE,
    FELT_DARK,
    FELT_LINE,
    FPS,
    GOLD,
    GREEN_CASH,
    HEIGHT,
    HITSTOP_SMASH,
    HUD_BG,
    HUD_HEIGHT,
    INK_DARK,
    INK_MUTED,
    LONG_RUBLE_UPKEEP_PER_SEC,
    MUSIC_END_EVENT,
    ORANGE_FIRE,
    PADDLE_HEIGHT,
    PADDLE_IMAGE,
    PADDLE_MARGIN,
    PADDLE_WIDTH,
    PAPER,
    PAPER_SHADE,
    RED_HOT,
    SERVE_DELAY,
    SHADOW_FELT,
    SMASH_COOLDOWN,
    START_CAPITAL,
    TEXT_LIGHT,
    TEXT_MUTED,
    WIDTH,
    WIN_CAPITAL,
    WOOD_DARK,
    WOOD_LIGHT,
    WOOD_MID,
    format_rub,
    get_font,
    get_mono_font,
    get_serif_font,
    load_image,
    wrap_text,
)
from entities import (
    Ball,
    BotAI,
    FloatingText,
    Paddle,
    Particle,
    ShieldBlock,
    TaxZone,
    spawn_burst,
)
from sound import SoundManager

STATE_TITLE = "title"
STATE_PLAYING = "playing"
STATE_CARD_CHOICE = "card_choice"
STATE_PAUSED = "paused"
STATE_GAME_OVER = "game_over"


def _draw_dashed_polyline(
    surface: pygame.Surface,
    color: tuple[int, int, int, int],
    points: list[tuple[float, float]],
    dash_len: float = 10.0,
    gap_len: float = 8.0,
    width: int = 2,
) -> None:
    if len(points) < 2:
        return
    overlay = pygame.Surface(surface.get_size(), pygame.SRCALPHA)
    draw_on = True
    rem = dash_len

    for i in range(len(points) - 1):
        x1, y1 = points[i]
        x2, y2 = points[i + 1]
        dx = x2 - x1
        dy = y2 - y1
        seg_len = math.hypot(dx, dy)
        if seg_len < 1e-4:
            continue
        ux, uy = dx / seg_len, dy / seg_len
        pos = 0.0
        while pos < seg_len:
            step = min(rem, seg_len - pos)
            if draw_on:
                sx = x1 + ux * pos
                sy = y1 + uy * pos
                ex = x1 + ux * (pos + step)
                ey = y1 + uy * (pos + step)
                pygame.draw.line(overlay, color, (sx, sy), (ex, ey), width)
            pos += step
            rem -= step
            if rem <= 1e-4:
                draw_on = not draw_on
                rem = dash_len if draw_on else gap_len

    surface.blit(overlay, (0, 0))


class Game:
    def __init__(self, screen: pygame.Surface, rng: random.Random | None = None):
        self.screen = screen
        self.canvas = pygame.Surface((WIDTH, HEIGHT))
        self.rng = rng if rng is not None else random.Random()
        self.sound = SoundManager()

        self.raw_paddle_img = load_image(PADDLE_IMAGE, (PADDLE_WIDTH, PADDLE_HEIGHT))
        self.raw_ball_img = load_image(BALL_IMAGE, (BALL_RADIUS * 2, BALL_RADIUS * 2))

        self.state = STATE_TITLE
        self.running = True

        self.player_paddle = Paddle(
            PADDLE_MARGIN,
            HUD_HEIGHT + (HEIGHT - HUD_HEIGHT - PADDLE_HEIGHT) // 2,
            "left",
            raw_image=self.raw_paddle_img,
        )
        self.bot_paddle = Paddle(
            WIDTH - PADDLE_MARGIN - PADDLE_WIDTH,
            HUD_HEIGHT + (HEIGHT - HUD_HEIGHT - PADDLE_HEIGHT) // 2,
            "right",
            raw_image=self.raw_paddle_img,
            recolor_crimson=True,
        )
        self.bot_ai = BotAI(rng=self.rng)
        self.table_bg = self._build_table_surface()

        self.player_capital = START_CAPITAL
        self.bot_capital = START_CAPITAL
        self.player_cards: dict[str, int] = {}
        self.bot_cards: dict[str, int] = {}

        self.player_shields: list[ShieldBlock] = []
        self.bot_shields: list[ShieldBlock] = []
        self.tax_zones: list[TaxZone] = []

        self.balls: list[Ball] = []
        self.particles: list[Particle] = []
        self.floating_texts: list[FloatingText] = []

        self.card_choices: list[CardDef] = []
        self.card_rects: list[pygame.Rect] = []
        self.hovered_card_idx = -1
        self.title_btn_rect = pygame.Rect(0, 0, 0, 0)
        self.gameover_btn_rect = pygame.Rect(0, 0, 0, 0)

        self.hitstop_timer = 0.0
        self.shake_intensity = 0.0
        self.banner_text = ""
        self.banner_timer = 0.0
        self.banner_color = GOLD

        self._player_upkeep_acc = 0.0
        self._bot_upkeep_acc = 0.0

        self.rallies_played = 0
        self.max_pot = BASE_POT
        self.longest_rally = 0
        self.player_smashes = 0
        self.winner: str | None = None
        self.win_reason = ""

        self._reset_match(keep_state=True)
        self.sound.start_music()
        self.sound.set_music_ducked(True)

    def _reset_match(self, keep_state: bool = False) -> None:
        self.player_capital = START_CAPITAL
        self.bot_capital = START_CAPITAL
        self.player_cards.clear()
        self.bot_cards.clear()
        self.player_shields.clear()
        self.bot_shields.clear()
        self.tax_zones.clear()
        self.particles.clear()
        self.floating_texts.clear()
        self.card_choices.clear()

        self.player_paddle.set_height(PADDLE_HEIGHT)
        self.bot_paddle.set_height(PADDLE_HEIGHT)
        self.player_paddle.smash_cooldown_max = SMASH_COOLDOWN
        self.bot_paddle.smash_cooldown_max = SMASH_COOLDOWN * 1.4

        center_y = HUD_HEIGHT + (HEIGHT - HUD_HEIGHT - PADDLE_HEIGHT) // 2
        self.player_paddle.y = float(center_y)
        self.bot_paddle.y = float(center_y)
        self.player_paddle.reset_for_rally()
        self.bot_paddle.reset_for_rally()

        self.hitstop_timer = 0.0
        self.shake_intensity = 0.0
        self.banner_text = ""
        self.banner_timer = 0.0
        self._player_upkeep_acc = 0.0
        self._bot_upkeep_acc = 0.0

        self.rallies_played = 0
        self.max_pot = BASE_POT
        self.longest_rally = 0
        self.player_smashes = 0
        self.winner = None
        self.win_reason = ""

        self._spawn_rally_balls(serve_toward="right")
        if not keep_state:
            self.state = STATE_PLAYING

    def start_match(self) -> None:
        self._reset_match(keep_state=False)
        self.sound.stop_match_end()
        self.sound.set_music_ducked(False)
        self.sound.play_card()

    def _spawn_shields(self, side: str) -> None:
        target = self.player_shields if side == "left" else self.bot_shields
        target.clear()
        play_h = HEIGHT - HUD_HEIGHT
        slot_h = play_h / 3.0
        block_h = int(slot_h * 0.62)
        for i in range(3):
            y = HUD_HEIGHT + i * slot_h + (slot_h - block_h) / 2.0
            target.append(ShieldBlock(side, y, block_h))

    def _spawn_rally_balls(self, serve_toward: str = "right") -> None:
        self.balls.clear()
        self.player_paddle.reset_for_rally()
        self.bot_paddle.reset_for_rally()

        dir_x = 1.0 if serve_toward == "right" else -1.0
        angle = self.rng.uniform(-0.34, 0.34)
        vx = dir_x * BASE_BALL_SPEED * math.cos(angle)
        vy = BASE_BALL_SPEED * math.sin(angle)
        center_y = (HUD_HEIGHT + HEIGHT) / 2.0

        main_ball = Ball(
            WIDTH / 2.0,
            center_y,
            vx,
            vy,
            BALL_RADIUS,
            BASE_POT,
            raw_image=self.raw_ball_img,
            is_credit=False,
            serve_delay=SERVE_DELAY,
        )
        self.balls.append(main_ball)

        total_credits = self.player_cards.get("inflation", 0) + self.bot_cards.get("inflation", 0)
        for idx in range(total_credits):
            c_dir = -dir_x if idx % 2 == 0 else dir_x
            c_ang = self.rng.uniform(-0.52, 0.52)
            c_speed = BASE_BALL_SPEED * 1.18
            y_off = (-70.0 if idx % 2 == 0 else 70.0)
            self.balls.append(
                Ball(
                    WIDTH / 2.0,
                    center_y + y_off,
                    c_dir * c_speed * math.cos(c_ang),
                    c_speed * math.sin(c_ang),
                    CREDIT_BALL_RADIUS,
                    CREDIT_BASE_POT,
                    raw_image=self.raw_ball_img,
                    is_credit=True,
                    serve_delay=SERVE_DELAY + 0.35 + idx * 0.25,
                )
            )

        self.bot_ai.on_ball_hit(
            self.bot_cards.get("insider", 0) > 0,
            rally_hits=0,
            was_smashed=False,
        )

    def apply_card(self, owner: str, card: CardDef) -> None:
        cards = self.player_cards if owner == "player" else self.bot_cards
        paddle = self.player_paddle if owner == "player" else self.bot_paddle
        side = "left" if owner == "player" else "right"

        cards[card.id] = cards.get(card.id, 0) + 1

        if card.id == "offshore":
            self._spawn_shields(side)
        elif card.id == "tax_zone":
            idx = len(self.tax_zones)
            x_offset = 0.0 if idx == 0 else (-42.0 if idx % 2 == 1 else 42.0)
            self.tax_zones.append(TaxZone(x_offset=x_offset, phase=0.25 + idx * 0.37))
        elif card.id == "long_ruble":
            stacks = cards["long_ruble"]
            new_h = int(round(PADDLE_HEIGHT * (1.35 ** stacks)))
            paddle.set_height(new_h)
        elif card.id == "cashback":
            stacks = cards["cashback"]
            base_cd = SMASH_COOLDOWN if owner == "player" else SMASH_COOLDOWN * 1.4
            paddle.smash_cooldown_max = max(0.24, base_cd * (0.75 ** stacks))

    def choose_player_card(self, index: int) -> bool:
        if self.state != STATE_CARD_CHOICE or not (0 <= index < len(self.card_choices)):
            return False
        chosen = self.card_choices[index]
        self.apply_card("player", chosen)
        self.sound.play_card()
        self.banner_text = f"ТЫ ВЗЯЛ СХЕМУ: «{chosen.title}»"
        self.banner_color = chosen.color
        self.banner_timer = 2.0
        self.card_choices.clear()
        self._spawn_rally_balls(serve_toward="right")
        self.sound.set_music_ducked(False)
        self.state = STATE_PLAYING
        return True

    def _check_match_end(self) -> bool:
        if self.player_capital >= WIN_CAPITAL:
            self.winner = "player"
            self.win_reason = f"Ты первым накопил {format_rub(WIN_CAPITAL)}!"
            self.state = STATE_GAME_OVER
            self.sound.play_match_end(player_won=True)
            return True
        if self.bot_capital <= 0:
            self.winner = "player"
            self.win_reason = "Банкир обанкротился — полный разгром!"
            self.state = STATE_GAME_OVER
            self.sound.play_match_end(player_won=True)
            return True
        if self.bot_capital >= WIN_CAPITAL:
            self.winner = "bot"
            self.win_reason = f"Банкир первым сорвал {format_rub(WIN_CAPITAL)}."
            self.state = STATE_GAME_OVER
            self.sound.play_match_end(player_won=False)
            return True
        if self.player_capital <= 0:
            self.winner = "bot"
            self.win_reason = "Твой баланс ушёл в ноль — банкротство."
            self.state = STATE_GAME_OVER
            self.sound.play_match_end(player_won=False)
            return True
        return False

    def _score_goal(self, ball: Ball, scorer: str) -> None:
        amount = ball.pot
        if scorer == "player":
            self.player_capital += amount
            self.bot_capital = max(0, self.bot_capital - amount)
            goal_x = WIDTH - 60
            color = GREEN_CASH
            label = f"+{format_rub(amount)}"
        else:
            self.bot_capital += amount
            self.player_capital = max(0, self.player_capital - amount)
            goal_x = 60
            color = RED_HOT
            label = f"-{format_rub(amount)}"

        spawn_burst(self.particles, goal_x, ball.y, color, count=22, speed=320.0)
        self.floating_texts.append(FloatingText(goal_x, ball.y - 16, label, color, life=1.15, size=22))
        self.shake_intensity = max(self.shake_intensity, 8.0 if not ball.is_credit else 4.0)
        self.sound.play_goal(player_scored=(scorer == "player"))

        if ball.is_credit:
            self._check_match_end()
            return

        self.rallies_played += 1
        self.max_pot = max(self.max_pot, amount)
        self.longest_rally = max(self.longest_rally, ball.rally_hits)

        if self._check_match_end():
            return

        if scorer == "bot":
            damaged = any(not s.alive for s in self.player_shields)
            self.card_choices = draw_card_choices(
                self.player_cards, k=3, rng=self.rng, damaged_shields=damaged
            )
            self.hovered_card_idx = -1
            self.state = STATE_CARD_CHOICE
            self.sound.set_music_ducked(True)
        else:
            damaged = any(not s.alive for s in self.bot_shields)
            bot_choices = draw_card_choices(
                self.bot_cards, k=3, rng=self.rng, damaged_shields=damaged
            )
            picked = self.bot_ai.choose_card(bot_choices, self.bot_capital, self.player_capital)
            self.apply_card("bot", picked)
            self.banner_text = f"БАНКИР ВЗЯЛ СХЕМУ: «{picked.title}»"
            self.banner_color = BOT_CRIMSON
            self.banner_timer = 2.2
            self._spawn_rally_balls(serve_toward="left")

    def handle_event(self, event: pygame.event.Event) -> None:
        if event.type == pygame.QUIT:
            self.running = False
            return

        if event.type == MUSIC_END_EVENT:
            next_name = self.sound.handle_music_end()
            if next_name and self.state == STATE_PLAYING:
                self.banner_text = f"ТРЕК: {next_name}"
                self.banner_color = BRASS_LIGHT
                self.banner_timer = 1.8
            return

        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_m:
                self.sound.toggle_mute()
                return

            if event.key == pygame.K_n and self.state in (
                STATE_TITLE,
                STATE_PLAYING,
                STATE_CARD_CHOICE,
                STATE_PAUSED,
            ):
                track_name = self.sound.next_track()
                if track_name:
                    self.banner_text = f"ТРЕК: {track_name}"
                    self.banner_color = BRASS_LIGHT
                    self.banner_timer = 2.0
                return

            if self.state == STATE_TITLE:
                if event.key in (pygame.K_SPACE, pygame.K_RETURN):
                    self.start_match()
                elif event.key == pygame.K_ESCAPE:
                    self.running = False
                return

            if self.state == STATE_GAME_OVER:
                if event.key in (pygame.K_SPACE, pygame.K_RETURN, pygame.K_r):
                    self.start_match()
                elif event.key == pygame.K_ESCAPE:
                    self.running = False
                return

            if self.state == STATE_PAUSED:
                if event.key in (pygame.K_p, pygame.K_ESCAPE, pygame.K_SPACE):
                    self.state = STATE_PLAYING
                    self.sound.set_music_ducked(False)
                elif event.key == pygame.K_r:
                    self.start_match()
                return

            if self.state == STATE_CARD_CHOICE:
                if event.key in (pygame.K_1, pygame.K_KP1):
                    self.choose_player_card(0)
                elif event.key in (pygame.K_2, pygame.K_KP2):
                    self.choose_player_card(1)
                elif event.key in (pygame.K_3, pygame.K_KP3):
                    self.choose_player_card(2)
                return

            if self.state == STATE_PLAYING:
                if event.key in (pygame.K_p, pygame.K_ESCAPE):
                    self.state = STATE_PAUSED
                    self.sound.set_music_ducked(True)
                elif event.key in (pygame.K_SPACE, pygame.K_d, pygame.K_RIGHT):
                    if self.player_paddle.trigger_smash():
                        self.player_smashes += 1
                        self.sound.play_woosh()

        elif event.type == pygame.MOUSEMOTION:
            if self.state == STATE_CARD_CHOICE:
                self.hovered_card_idx = -1
                for idx, rect in enumerate(self.card_rects):
                    if rect.collidepoint(event.pos):
                        self.hovered_card_idx = idx
                        break

        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self.state == STATE_TITLE and self.title_btn_rect.collidepoint(event.pos):
                self.start_match()
            elif self.state == STATE_GAME_OVER and self.gameover_btn_rect.collidepoint(event.pos):
                self.start_match()
            elif self.state == STATE_CARD_CHOICE:
                for idx, rect in enumerate(self.card_rects):
                    if rect.collidepoint(event.pos):
                        self.choose_player_card(idx)
                        break

    def update(self, dt: float) -> None:
        dt = min(dt, 0.05)

        if self.banner_timer > 0.0:
            self.banner_timer = max(0.0, self.banner_timer - dt)

        if self.shake_intensity > 0.0:
            self.shake_intensity = max(0.0, self.shake_intensity - 28.0 * dt)

        self.particles = [p for p in self.particles if p.update(dt)]
        self.floating_texts = [f for f in self.floating_texts if f.update(dt)]

        if self.state != STATE_PLAYING:
            return

        if self.hitstop_timer > 0.0:
            self.hitstop_timer = max(0.0, self.hitstop_timer - dt)
            return

        keys = pygame.key.get_pressed()
        self.player_paddle.update_timers(dt)
        self.player_paddle.move_player(keys, dt)

        self.bot_paddle.update_timers(dt)
        if self.bot_ai.update(
            self.bot_paddle,
            self.balls,
            dt,
            bot_has_insider=self.bot_cards.get("insider", 0) > 0,
        ):
            self.sound.play_woosh()

        for tz in self.tax_zones:
            tz.update(dt)

        for ball in self.balls:
            ball.tick_timers(dt)

        live_rally = any(b.serve_timer <= 0.0 for b in self.balls)
        if live_rally:
            p_long = self.player_cards.get("long_ruble", 0)
            if p_long > 0:
                self._player_upkeep_acc += LONG_RUBLE_UPKEEP_PER_SEC * p_long * dt
                if self._player_upkeep_acc >= 1.0:
                    drain = int(self._player_upkeep_acc)
                    self._player_upkeep_acc -= drain
                    self.player_capital = max(0, self.player_capital - drain)

            b_long = self.bot_cards.get("long_ruble", 0)
            if b_long > 0:
                self._bot_upkeep_acc += LONG_RUBLE_UPKEEP_PER_SEC * b_long * dt
                if self._bot_upkeep_acc >= 1.0:
                    drain = int(self._bot_upkeep_acc)
                    self._bot_upkeep_acc -= drain
                    self.bot_capital = max(0, self.bot_capital - drain)

            if self._check_match_end():
                return

        max_spd = max((math.hypot(b.vx, b.vy) for b in self.balls), default=BASE_BALL_SPEED)
        substeps = max(1, min(10, int(math.ceil(max_spd * dt / 6.0))))
        sub_dt = dt / substeps

        goal_events: list[tuple[Ball, str]] = []
        scored_ids: set[int] = set()

        for _ in range(substeps):
            for ball in self.balls:
                if id(ball) in scored_ids:
                    continue

                if ball.update_substep(sub_dt):
                    self.sound.play_wall()

                for owner, paddle in (("player", self.player_paddle), ("bot", self.bot_paddle)):
                    hit, was_smash = ball.handle_paddle_collision(paddle)
                    if not hit:
                        continue

                    self.max_pot = max(self.max_pot, ball.pot)
                    self.longest_rally = max(self.longest_rally, ball.rally_hits)

                    if was_smash:
                        self.hitstop_timer = HITSTOP_SMASH
                        self.shake_intensity = max(self.shake_intensity, 9.5)
                        self.sound.play_smash()
                        spawn_burst(self.particles, ball.x, ball.y, ORANGE_FIRE, count=18, speed=300.0)
                        self.floating_texts.append(
                            FloatingText(ball.x, ball.y - 34, "СМЭШ x2!", GOLD, life=0.75, size=18)
                        )
                    else:
                        self.shake_intensity = max(self.shake_intensity, 2.2)
                        self.sound.play_hit(ball.rally_hits)
                        color = BLUE_PLAYER if owner == "player" else BOT_CRIMSON
                        spawn_burst(self.particles, ball.x, ball.y, color, count=7, speed=160.0)

                    cb_stacks = (self.player_cards if owner == "player" else self.bot_cards).get("cashback", 0)
                    if cb_stacks > 0:
                        bonus = CASHBACK_BASE * cb_stacks
                        if owner == "player":
                            self.player_capital += bonus
                        else:
                            self.bot_capital += bonus
                        self.sound.play_cashback()
                        self.floating_texts.append(
                            FloatingText(paddle.rect.centerx, paddle.rect.top - 10, f"+{format_rub(bonus)}", GREEN_CASH, life=0.75, size=14)
                        )

                    if owner == "player":
                        self.bot_ai.on_ball_hit(
                            self.bot_cards.get("insider", 0) > 0,
                            rally_hits=ball.rally_hits,
                            was_smashed=was_smash,
                        )

                for shield in self.player_shields:
                    if shield.check_ball(ball):
                        self.sound.play_shield()
                        self.shake_intensity = max(self.shake_intensity, 5.0)
                        spawn_burst(self.particles, shield.rect.right, ball.y, GOLD, count=14, speed=220.0)
                        self.floating_texts.append(
                            FloatingText(shield.rect.right + 28, ball.y, "ОФФШОР!", GOLD, life=0.8, size=15)
                        )
                for shield in self.bot_shields:
                    if shield.check_ball(ball):
                        self.sound.play_shield()
                        self.shake_intensity = max(self.shake_intensity, 5.0)
                        spawn_burst(self.particles, shield.rect.left, ball.y, GOLD, count=14, speed=220.0)
                        self.floating_texts.append(
                            FloatingText(shield.rect.left - 28, ball.y, "ОФФШОР!", GOLD, life=0.8, size=15)
                        )

                for tz in self.tax_zones:
                    lost = tz.check_ball(ball, rng=self.rng)
                    if lost > 0:
                        self.sound.play_tax()
                        self.shake_intensity = max(self.shake_intensity, 4.0)
                        spawn_burst(self.particles, ball.x, ball.y, RED_HOT, count=10, speed=180.0)
                        self.floating_texts.append(
                            FloatingText(tz.rect.centerx, tz.rect.top - 10, f"НАЛОГ -{format_rub(lost)}", RED_HOT, life=0.95, size=15)
                        )

                if ball.x + ball.radius < 0.0:
                    scored_ids.add(id(ball))
                    goal_events.append((ball, "bot"))
                elif ball.x - ball.radius > WIDTH:
                    scored_ids.add(id(ball))
                    goal_events.append((ball, "player"))

        if goal_events:
            credit_scored_ids = {id(b) for b, _ in goal_events if b.is_credit}
            if credit_scored_ids:
                self.balls = [b for b in self.balls if id(b) not in credit_scored_ids]
            for ball, scorer in goal_events:
                if self.state != STATE_PLAYING:
                    break
                self._score_goal(ball, scorer)

    def _build_table_surface(self) -> pygame.Surface:
        """Рисует текстурированное покерное сукно с разметкой стола один раз при старте."""
        bg = pygame.Surface((WIDTH, HEIGHT))
        bg.fill(FELT_DARK)

        # Основной покерный стол внутри тёмной рамки сукна
        inner_rect = pygame.Rect(12, HUD_HEIGHT + 8, WIDTH - 24, HEIGHT - HUD_HEIGHT - 16)
        pygame.draw.rect(bg, FELT_BASE, inner_rect, border_radius=12)

        # Лёгкая фактура ворса сукна
        grain_rng = random.Random(1337)
        for _ in range(1400):
            gx = grain_rng.randint(inner_rect.left + 4, inner_rect.right - 4)
            gy = grain_rng.randint(inner_rect.top + 4, inner_rect.bottom - 4)
            dot_col = (19, 55, 39) if grain_rng.random() < 0.55 else (26, 73, 52)
            bg.set_at((gx, gy), dot_col)

        # Двойная латунно-меловая окантовка стола
        pygame.draw.rect(bg, FELT_LINE, inner_rect, width=2, border_radius=12)
        pygame.draw.rect(bg, BRASS_DARK, inner_rect.inflate(-10, -10), width=1, border_radius=9)

        # Центральный круг, ромб и пунктирная линия стола
        cx = WIDTH // 2
        cy = (HUD_HEIGHT + HEIGHT) // 2
        pygame.draw.circle(bg, FELT_LINE, (cx, cy), 76, width=2)
        pygame.draw.circle(bg, FELT_DARK, (cx, cy), 68, width=1)
        diamond = [(cx, cy - 16), (cx + 12, cy), (cx, cy + 16), (cx - 12, cy)]
        pygame.draw.polygon(bg, (30, 82, 59), diamond)
        pygame.draw.polygon(bg, FELT_LINE, diamond, width=1)

        for y in range(HUD_HEIGHT + 22, HEIGHT - 22, 22):
            pygame.draw.line(bg, FELT_LINE, (cx, y), (cx, min(HEIGHT - 22, y + 11)), 2)

        return bg

    def _draw_bevel_button(
        self,
        surface: pygame.Surface,
        rect: pygame.Rect,
        fill_color: tuple[int, int, int],
        label: str,
        text_color: tuple[int, int, int] = INK_DARK,
        font_size: int = 18,
    ) -> None:
        lip_color = (
            max(0, fill_color[0] - 58),
            max(0, fill_color[1] - 58),
            max(0, fill_color[2] - 58),
        )
        pygame.draw.rect(surface, INK_DARK, rect.move(0, 5), border_radius=6)
        pygame.draw.rect(surface, lip_color, rect.move(0, 3), border_radius=6)
        pygame.draw.rect(surface, fill_color, rect, border_radius=6)
        pygame.draw.rect(surface, INK_DARK, rect, width=2, border_radius=6)
        bt = get_serif_font(font_size, bold=True).render(label, True, text_color)
        surface.blit(bt, (rect.centerx - bt.get_width() // 2, rect.centery - bt.get_height() // 2))

    def _draw_mini_cards(
        self,
        surface: pygame.Surface,
        cards: dict[str, int],
        start_x: int,
        y: int,
        align_right: bool = False,
    ) -> None:
        font_code = get_mono_font(10, bold=True)
        font_cnt = get_mono_font(9, bold=True)
        items = [(cid, cnt) for cid, cnt in cards.items() if cnt > 0]
        if not items:
            return

        card_w, card_h, gap = 24, 34, 5
        n = len(items)
        cursor_x = start_x - (n * card_w + max(0, n - 1) * gap) if align_right else start_x

        for cid, cnt in items:
            cdef = CARD_BY_ID.get(cid)
            accent = cdef.color if cdef else GOLD
            code = CARD_BADGE_LABELS.get(cid, cid[:2].upper())
            rect = pygame.Rect(cursor_x, y, card_w, card_h)

            pygame.draw.rect(surface, (14, 10, 8), rect.move(2, 3), border_radius=3)
            pygame.draw.rect(surface, PAPER, rect, border_radius=3)
            pygame.draw.rect(surface, accent, (rect.x + 2, rect.y + 2, card_w - 4, 5), border_radius=1)
            pygame.draw.rect(surface, INK_DARK, rect, width=1, border_radius=3)

            cs = font_code.render(code, True, INK_DARK)
            surface.blit(cs, (rect.centerx - cs.get_width() // 2, rect.y + 9))
            if cnt > 1:
                ms = font_cnt.render(f"×{cnt}", True, accent)
                surface.blit(ms, (rect.centerx - ms.get_width() // 2, rect.bottom - 12))
            elif cdef is not None:
                ss = get_font(10, bold=True).render(cdef.suit, True, accent)
                surface.blit(ss, (rect.centerx - ss.get_width() // 2, rect.bottom - 13))

            cursor_x += card_w + gap

    def _draw_hud(self, surface: pygame.Surface) -> None:
        pygame.draw.rect(surface, WOOD_DARK, (0, 0, WIDTH, HUD_HEIGHT))
        pygame.draw.line(surface, WOOD_LIGHT, (0, HUD_HEIGHT - 3), (WIDTH, HUD_HEIGHT - 3), 1)
        pygame.draw.line(surface, BRASS, (0, HUD_HEIGHT - 2), (WIDTH, HUD_HEIGHT - 2), 2)

        font_lbl = get_font(10, bold=True)
        font_val = get_mono_font(20, bold=True)

        # Левая плашка игрока (синяя фишка Balatro)
        p_plaque = pygame.Rect(14, 10, 178, 50)
        pygame.draw.rect(surface, (24, 64, 114), p_plaque.move(0, 3), border_radius=4)
        pygame.draw.rect(surface, BLUE_PLAYER, p_plaque, border_radius=4)
        pygame.draw.rect(surface, INK_DARK, p_plaque, width=2, border_radius=4)
        p_lbl = font_lbl.render("ТЫ  ·  ЛЕВАЯ", True, (220, 238, 255))
        p_val = font_val.render(format_rub(self.player_capital), True, PAPER)
        surface.blit(p_lbl, (p_plaque.x + 10, p_plaque.y + 5))
        surface.blit(p_val, (p_plaque.x + 10, p_plaque.y + 21))

        self._draw_mini_cards(surface, self.player_cards, p_plaque.right + 10, 18, align_right=False)

        # Правая плашка Банкира (красная фишка Balatro)
        b_plaque = pygame.Rect(WIDTH - 14 - 178, 10, 178, 50)
        pygame.draw.rect(surface, (116, 26, 30), b_plaque.move(0, 3), border_radius=4)
        pygame.draw.rect(surface, BOT_CRIMSON, b_plaque, border_radius=4)
        pygame.draw.rect(surface, INK_DARK, b_plaque, width=2, border_radius=4)
        b_lbl = font_lbl.render("БАНКИР  ·  ИИ", True, (255, 224, 224))
        b_val = font_val.render(format_rub(self.bot_capital), True, PAPER)
        surface.blit(b_lbl, (b_plaque.right - 10 - b_lbl.get_width(), b_plaque.y + 5))
        surface.blit(b_val, (b_plaque.right - 10 - b_val.get_width(), b_plaque.y + 21))

        self._draw_mini_cards(surface, self.bot_cards, b_plaque.left - 10, 18, align_right=True)

        # Центральное табло банка в латунной рамке
        main_ball = next((b for b in self.balls if not b.is_credit), None)
        cur_pot = main_ball.pot if main_ball else BASE_POT
        cur_hits = main_ball.rally_hits if main_ball else 0

        pot_box = pygame.Rect(WIDTH // 2 - 126, 9, 252, 52)
        pygame.draw.rect(surface, WOOD_MID, pot_box, border_radius=5)
        pygame.draw.rect(surface, BRASS, pot_box, width=2, border_radius=5)

        pot_txt = get_mono_font(19, bold=True).render(f"БАНК {format_rub(cur_pot)}", True, BRASS_LIGHT)
        sub_txt = get_mono_font(11, bold=True).render(
            f"ЦЕЛЬ {format_rub(WIN_CAPITAL)}  /  УДАР {cur_hits}", True, TEXT_MUTED
        )
        surface.blit(pot_txt, (pot_box.centerx - pot_txt.get_width() // 2, pot_box.y + 6))
        surface.blit(sub_txt, (pot_box.centerx - sub_txt.get_width() // 2, pot_box.y + 32))

    def _draw_playfield(self, surface: pygame.Surface) -> None:
        surface.blit(self.table_bg, (0, 0))

        if self.player_cards.get("insider", 0) > 0:
            for ball in self.balls:
                if ball.vx < 0.0 and ball.serve_timer <= 0.0:
                    pts = ball.predict_trajectory(self.player_paddle.rect.right)
                    _draw_dashed_polyline(surface, (*CYAN_INFO, 195), pts, dash_len=9.0, gap_len=7.0, width=2)

        for tz in self.tax_zones:
            tz.draw(surface)
        for shield in self.player_shields:
            shield.draw(surface)
        for shield in self.bot_shields:
            shield.draw(surface)

        self.player_paddle.draw(surface)
        self.bot_paddle.draw(surface)

        for ball in self.balls:
            ball.draw(surface)

        for p in self.particles:
            p.draw(surface)
        for ft in self.floating_texts:
            ft.draw(surface)

        self._draw_hud(surface)

        if self.state == STATE_PLAYING and self.banner_timer > 0.0 and self.banner_text:
            b_font = get_serif_font(15, bold=True)
            b_surf = b_font.render(self.banner_text, True, INK_DARK)
            pad_x, pad_y = 18, 7
            bw = b_surf.get_width() + pad_x * 2 + 6
            bh = b_surf.get_height() + pad_y * 2
            bx = WIDTH // 2 - bw // 2
            by = HUD_HEIGHT + 12
            rect = pygame.Rect(bx, by, bw, bh)
            pygame.draw.rect(surface, SHADOW_FELT, rect.move(3, 4), border_radius=4)
            pygame.draw.rect(surface, PAPER, rect, border_radius=4)
            pygame.draw.rect(surface, self.banner_color, (rect.x + 2, rect.y + 2, 6, bh - 4), border_radius=2)
            pygame.draw.rect(surface, INK_DARK, rect, width=2, border_radius=4)
            surface.blit(b_surf, (bx + pad_x + 4, by + pad_y))

        if self.state == STATE_PLAYING:
            esc_font = get_mono_font(12, bold=True)
            esc_txt = "Esc — пауза"
            esc_s = esc_font.render(esc_txt, True, (156, 186, 166))
            esc_sh = esc_font.render(esc_txt, True, SHADOW_FELT)
            ex = WIDTH - 28 - esc_s.get_width()
            ey = HEIGHT - 36
            surface.blit(esc_sh, (ex + 1, ey + 1))
            surface.blit(esc_s, (ex, ey))

    def _draw_overlay_dim(self, surface: pygame.Surface, alpha: int = 175) -> None:
        dim = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        dim.fill((10, 22, 16, alpha))
        surface.blit(dim, (0, 0))

    def _draw_title_overlay(self, surface: pygame.Surface) -> None:
        self._draw_overlay_dim(surface, 180)

        panel_w, panel_h = 640, 444
        px = WIDTH // 2 - panel_w // 2
        py = HEIGHT // 2 - panel_h // 2
        panel = pygame.Rect(px, py, panel_w, panel_h)
        pygame.draw.rect(surface, SHADOW_FELT, panel.move(6, 8), border_radius=8)
        pygame.draw.rect(surface, WOOD_DARK, panel, border_radius=8)
        pygame.draw.rect(surface, BRASS, panel, width=2, border_radius=8)
        pygame.draw.rect(surface, WOOD_LIGHT, panel.inflate(-10, -10), width=1, border_radius=6)

        if self.raw_ball_img is not None:
            icon = pygame.transform.smoothscale(self.raw_ball_img, (62, 62))
            surface.blit(icon, (WIDTH // 2 - 31, py + 22))

        title = get_serif_font(32, bold=True).render("ПИНГ-ПОНГ НА БАБКИ", True, BRASS_LIGHT)
        sub = get_font(14, bold=True).render(
            "Ты за левым краем стола  /  Против Банкира", True, TEXT_MUTED
        )
        surface.blit(title, (WIDTH // 2 - title.get_width() // 2, py + 94))
        surface.blit(sub, (WIDTH // 2 - sub.get_width() // 2, py + 136))

        info_box = pygame.Rect(px + 34, py + 174, panel_w - 68, 172)
        pygame.draw.rect(surface, PAPER, info_box, border_radius=6)
        pygame.draw.rect(surface, INK_DARK, info_box, width=2, border_radius=6)

        rules = [
            f"Ставка: старт {format_rub(START_CAPITAL)}, победа на {format_rub(WIN_CAPITAL)} или разорение Банкира.",
            "Смэш (Пробел / D / →): выпад ракеткой удваивает банк мяча.",
            "Схемы: проигравший гол добирает 1 из 3 карт-модификаторов.",
            "Движение: W / S или ↑ / ↓   |   P — пауза   |   N — трек   |   M — звук.",
        ]
        rule_font = get_font(14)
        ry = info_box.y + 16
        for r in rules:
            for line in wrap_text(rule_font, r, info_box.width - 32):
                ls = rule_font.render(line, True, INK_DARK)
                surface.blit(ls, (info_box.x + 16, ry))
                ry += 20
            ry += 6

        btn_w, btn_h = 264, 48
        self.title_btn_rect = pygame.Rect(WIDTH // 2 - btn_w // 2, py + panel_h - 82, btn_w, btn_h)
        self._draw_bevel_button(surface, self.title_btn_rect, BRASS, "СДАТЬ КАРТЫ (Enter)", INK_DARK, 17)

        track_lbl = get_mono_font(11, bold=True).render(
            f"ТРЕК: {self.sound.current_track_name}", True, TEXT_MUTED
        )
        surface.blit(track_lbl, (WIDTH // 2 - track_lbl.get_width() // 2, py + panel_h - 24))

    def _draw_card_choice_overlay(self, surface: pygame.Surface) -> None:
        self._draw_overlay_dim(surface, 185)

        h_font = get_serif_font(30, bold=True)
        s_font = get_font(14, bold=True)
        title_txt = "ВЫБЕРИ СХЕМУ"
        title_s = h_font.render(title_txt, True, PAPER)
        title_sh = h_font.render(title_txt, True, INK_DARK)
        sub_s = s_font.render("Клавиши 1, 2, 3 или клик по карте", True, TEXT_MUTED)

        tx = WIDTH // 2 - title_s.get_width() // 2
        surface.blit(title_sh, (tx + 3, 99))
        surface.blit(title_s, (tx, 96))
        surface.blit(sub_s, (WIDTH // 2 - sub_s.get_width() // 2, 138))

        card_w, card_h = 244, 310
        gap = 28
        total_w = len(self.card_choices) * card_w + max(0, len(self.card_choices) - 1) * gap
        start_x = WIDTH // 2 - total_w // 2
        top_y = 182

        self.card_rects = []
        idx_font = get_mono_font(18, bold=True)
        suit_font = get_font(18, bold=True)
        cat_font = get_mono_font(11, bold=True)
        name_font = get_serif_font(22, bold=True)
        desc_font = get_font(14)

        for idx, card in enumerate(self.card_choices):
            hovered = idx == self.hovered_card_idx
            cx = start_x + idx * (card_w + gap)
            cy = top_y - (10 if hovered else 0)
            rect = pygame.Rect(cx, cy, card_w, card_h)
            self.card_rects.append(pygame.Rect(cx, top_y, card_w, card_h))

            # Тень игральной карты на зелёном сукне
            pygame.draw.rect(surface, SHADOW_FELT, rect.move(6, 10 if hovered else 7), border_radius=6)
            pygame.draw.rect(surface, PAPER, rect, border_radius=6)
            outer_col = BRASS_LIGHT if hovered else INK_DARK
            pygame.draw.rect(surface, outer_col, rect, width=3 if hovered else 2, border_radius=6)
            pygame.draw.rect(surface, card.color, rect.inflate(-16, -16), width=1, border_radius=4)

            # Угловые индексы карты (верхний левый + перевёрнутый смысл в правом нижнем)
            n_s = idx_font.render(str(idx + 1), True, card.color)
            s_s = suit_font.render(card.suit, True, card.color)
            surface.blit(n_s, (rect.x + 16, rect.y + 14))
            surface.blit(s_s, (rect.x + 17, rect.y + 34))

            surface.blit(s_s, (rect.right - 17 - s_s.get_width(), rect.bottom - 52))
            surface.blit(n_s, (rect.right - 16 - n_s.get_width(), rect.bottom - 34))

            # Категория и название по центру верхней половины
            cat_s = cat_font.render(card.subtitle.upper(), True, card.color)
            surface.blit(cat_s, (rect.centerx - cat_s.get_width() // 2, rect.y + 34))

            name_s = name_font.render(card.title, True, INK_DARK)
            surface.blit(name_s, (rect.centerx - name_s.get_width() // 2, rect.y + 68))

            pygame.draw.line(
                surface, PAPER_SHADE, (rect.x + 26, rect.y + 108), (rect.right - 26, rect.y + 108), 2
            )

            dy = rect.y + 124
            for line in wrap_text(desc_font, card.description, card_w - 52):
                ls = desc_font.render(line, True, INK_DARK)
                surface.blit(ls, (rect.x + 26, dy))
                dy += 21

            stacks = self.player_cards.get(card.id, 0)
            stack_txt = f"В КОЛОДЕ ×{stacks}" if stacks > 0 else "НОВАЯ"
            st_s = cat_font.render(stack_txt, True, INK_MUTED)
            surface.blit(st_s, (rect.x + 18, rect.bottom - 30))

    def _draw_paused_overlay(self, surface: pygame.Surface) -> None:
        self._draw_overlay_dim(surface, 175)
        box = pygame.Rect(WIDTH // 2 - 260, HEIGHT // 2 - 110, 520, 220)
        pygame.draw.rect(surface, SHADOW_FELT, box.move(5, 7), border_radius=8)
        pygame.draw.rect(surface, WOOD_DARK, box, border_radius=8)
        pygame.draw.rect(surface, BRASS, box, width=2, border_radius=8)

        t = get_serif_font(30, bold=True).render("ПАУЗА", True, BRASS_LIGHT)
        s1 = get_font(14).render("W / S или ↑ / ↓ — ракетка   |   Пробел / D / → — смэш", True, PAPER)
        s2 = get_font(14).render("P / Esc — продолжить   |   R — заново   |   N — трек   |   M — звук", True, TEXT_MUTED)
        s3 = get_mono_font(12, bold=True).render(f"ТРЕК: {self.sound.current_track_name}", True, BRASS_LIGHT)
        surface.blit(t, (box.centerx - t.get_width() // 2, box.y + 24))
        surface.blit(s1, (box.centerx - s1.get_width() // 2, box.y + 84))
        surface.blit(s2, (box.centerx - s2.get_width() // 2, box.y + 118))
        surface.blit(s3, (box.centerx - s3.get_width() // 2, box.y + 164))

    def _draw_game_over_overlay(self, surface: pygame.Surface) -> None:
        self._draw_overlay_dim(surface, 185)
        panel_w, panel_h = 540, 356
        px = WIDTH // 2 - panel_w // 2
        py = HEIGHT // 2 - panel_h // 2
        panel = pygame.Rect(px, py, panel_w, panel_h)
        accent = GREEN_CASH if self.winner == "player" else RED_HOT

        pygame.draw.rect(surface, SHADOW_FELT, panel.move(6, 8), border_radius=8)
        pygame.draw.rect(surface, WOOD_DARK, panel, border_radius=8)
        pygame.draw.rect(surface, accent, panel, width=2, border_radius=8)

        headline = "ТЫ СОРВАЛ БАНК!" if self.winner == "player" else "ТЫ ПРОГОРЕЛ"
        h_s = get_serif_font(32, bold=True).render(headline, True, accent)
        r_s = get_font(15).render(self.win_reason, True, PAPER)
        surface.blit(h_s, (WIDTH // 2 - h_s.get_width() // 2, py + 26))
        surface.blit(r_s, (WIDTH // 2 - r_s.get_width() // 2, py + 72))

        stat_box = pygame.Rect(px + 34, py + 112, panel_w - 68, 138)
        pygame.draw.rect(surface, PAPER, stat_box, border_radius=6)
        pygame.draw.rect(surface, INK_DARK, stat_box, width=2, border_radius=6)

        stats = [
            ("Твой итог / Банкир", f"{format_rub(self.player_capital)} / {format_rub(self.bot_capital)}"),
            ("Розыгрышей / Макс. банк", f"{self.rallies_played} / {format_rub(self.max_pot)}"),
            ("Макс. серия / Смэшей", f"{self.longest_rally} уд. / {self.player_smashes}"),
        ]
        lbl_f = get_font(14, bold=True)
        val_f = get_mono_font(15, bold=True)
        sy = stat_box.y + 18
        for k, v in stats:
            ks = lbl_f.render(k, True, INK_MUTED)
            vs = val_f.render(v, True, INK_DARK)
            surface.blit(ks, (stat_box.x + 16, sy))
            surface.blit(vs, (stat_box.right - 16 - vs.get_width(), sy))
            sy += 36

        btn_w, btn_h = 264, 48
        self.gameover_btn_rect = pygame.Rect(WIDTH // 2 - btn_w // 2, py + panel_h - 74, btn_w, btn_h)
        self._draw_bevel_button(surface, self.gameover_btn_rect, accent, "ИГРАТЬ СНОВА (Enter)", INK_DARK, 17)

    def render(self) -> None:
        self._draw_playfield(self.canvas)

        if self.state == STATE_TITLE:
            self._draw_title_overlay(self.canvas)
        elif self.state == STATE_CARD_CHOICE:
            self._draw_card_choice_overlay(self.canvas)
        elif self.state == STATE_PAUSED:
            self._draw_paused_overlay(self.canvas)
        elif self.state == STATE_GAME_OVER:
            self._draw_game_over_overlay(self.canvas)

        ox, oy = 0, 0
        if self.shake_intensity > 0.2:
            amp = int(round(self.shake_intensity))
            ox = self.rng.randint(-amp, amp)
            oy = self.rng.randint(-amp, amp)

        if ox != 0 or oy != 0:
            self.screen.fill(HUD_BG)
        self.screen.blit(self.canvas, (ox, oy))


def main() -> None:
    pygame.init()
    screen = pygame.display.set_mode((WIDTH, HEIGHT))
    pygame.display.set_caption("Пинг-понг на бабки")
    clock = pygame.time.Clock()

    game = Game(screen)

    while game.running:
        dt = clock.tick(FPS) / 1000.0
        for event in pygame.event.get():
            game.handle_event(event)
        game.update(dt)
        game.render()
        pygame.display.flip()

    pygame.quit()


if __name__ == "__main__":
    main()
