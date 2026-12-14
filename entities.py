import math
import random

import pygame

from cards import CardDef
from config import (
    BASE_BALL_SPEED,
    BASE_POT,
    BLUE_PLAYER,
    BOT_CRIMSON,
    BRASS,
    BRASS_LIGHT,
    CREDIT_BALL_RADIUS,
    CREDIT_BASE_POT,
    GOLD,
    HEIGHT,
    HUD_HEIGHT,
    INK_DARK,
    MAX_BALL_SPEED,
    MAX_CREDIT_POT,
    MAX_RALLY_POT,
    ORANGE_FIRE,
    PADDLE_HEIGHT,
    PADDLE_SPEED,
    PADDLE_WIDTH,
    PAPER,
    RED_HOT,
    SERVE_DELAY,
    SHADOW_FELT,
    SMASH_COOLDOWN,
    SMASH_DURATION,
    SMASH_LUNGE_PX,
    TEXT_LIGHT,
    WIDTH,
    WOOD_DARK,
    format_rub,
    get_font,
    get_mono_font,
    get_serif_font,
    recolor_banknotes_crimson,
    tint_surface,
)


def _clamp(value: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, value))


def _round_pot(value: float) -> int:
    return max(100, int(round(value / 50.0) * 50))


class Paddle:
    def __init__(
        self,
        x: float,
        y: float,
        side: str,
        raw_image: pygame.Surface | None = None,
        tint_color: tuple[int, int, int] | None = None,
        recolor_crimson: bool = False,
    ):
        self.base_x = float(x)
        self.x = float(x)
        self.y = float(y)
        self.vy = 0.0
        self.width = PADDLE_WIDTH
        self.height = PADDLE_HEIGHT
        self.side = side
        self.raw_image = raw_image
        self.tint_color = tint_color
        self.recolor_crimson = recolor_crimson
        self._scaled_cache: dict[tuple[int, int], pygame.Surface] = {}

        self.smash_timer = 0.0
        self.smash_cooldown = 0.0
        self.smash_cooldown_max = SMASH_COOLDOWN

        self.rect = pygame.Rect(int(round(self.x)), int(round(self.y)), self.width, self.height)

    @property
    def is_smashing(self) -> bool:
        return self.smash_timer > 0.0

    def _get_sprite(self) -> pygame.Surface | None:
        if self.raw_image is None:
            return None
        key = (self.width, self.height)
        surf = self._scaled_cache.get(key)
        if surf is None:
            surf = pygame.transform.smoothscale(self.raw_image, key)
            if self.recolor_crimson:
                surf = recolor_banknotes_crimson(surf)
            elif self.tint_color is not None:
                surf = tint_surface(surf, self.tint_color)
            self._scaled_cache[key] = surf
        return surf

    def set_height(self, new_height: int) -> None:
        center_y = self.y + self.height / 2.0
        self.height = max(44, min(220, int(new_height)))
        self.y = _clamp(center_y - self.height / 2.0, HUD_HEIGHT, HEIGHT - self.height)
        self._sync_rect()

    def reset_for_rally(self) -> None:
        self.smash_timer = 0.0
        self.smash_cooldown = 0.0
        self.x = self.base_x
        self.vy = 0.0
        self._sync_rect()

    def trigger_smash(self) -> bool:
        if self.smash_cooldown > 0.0 or self.smash_timer > 0.0:
            return False
        self.smash_timer = SMASH_DURATION
        self.smash_cooldown = self.smash_cooldown_max
        return True

    def update_timers(self, dt: float) -> None:
        if self.smash_timer > 0.0:
            self.smash_timer = max(0.0, self.smash_timer - dt)
        if self.smash_cooldown > 0.0:
            self.smash_cooldown = max(0.0, self.smash_cooldown - dt)

        if self.smash_timer > 0.0:
            progress = 1.0 - (self.smash_timer / SMASH_DURATION)
            lunge = math.sin(progress * math.pi) * SMASH_LUNGE_PX
        else:
            lunge = 0.0

        direction = 1.0 if self.side == "left" else -1.0
        self.x = self.base_x + direction * lunge
        self._sync_rect()

    def move_by(self, direction_y: float, dt: float, speed_scale: float = 1.0) -> None:
        prev_y = self.y
        self.y += direction_y * PADDLE_SPEED * speed_scale * dt
        self.y = _clamp(self.y, HUD_HEIGHT, HEIGHT - self.height)
        self.vy = (self.y - prev_y) / dt if dt > 0.0 else 0.0
        self._sync_rect()

    def move_player(self, keys, dt: float) -> None:
        if self.side != "left":
            return
        dy = 0.0
        if keys[pygame.K_w] or keys[pygame.K_UP]:
            dy -= 1.0
        if keys[pygame.K_s] or keys[pygame.K_DOWN]:
            dy += 1.0
        self.move_by(dy, dt)

    def _sync_rect(self) -> None:
        self.rect.x = int(round(self.x))
        self.rect.y = int(round(self.y))
        self.rect.width = self.width
        self.rect.height = self.height

    def draw(self, surface: pygame.Surface) -> None:
        accent = BLUE_PLAYER if self.side == "left" else BOT_CRIMSON

        # Тень на сукне под пачкой купюр
        shadow_rect = self.rect.move(4, 5)
        pygame.draw.rect(surface, SHADOW_FELT, shadow_rect, border_radius=3)

        if self.is_smashing:
            pygame.draw.rect(surface, BRASS_LIGHT, self.rect.inflate(6, 6), width=2, border_radius=2)
            pygame.draw.rect(surface, GOLD, self.rect.inflate(2, 2), width=2, border_radius=2)

        sprite = self._get_sprite()
        if sprite is not None:
            surface.blit(sprite, self.rect)
        else:
            pygame.draw.rect(surface, accent, self.rect, border_radius=4)
            pygame.draw.rect(surface, INK_DARK, self.rect, width=1, border_radius=4)

        # Компактный индикатор смэша под (или над) ракеткой — никогда не пересекается со щитами
        bar_w = max(18, self.width)
        bar_h = 4
        bar_x = self.rect.centerx - bar_w // 2
        bar_y = self.rect.bottom + 5 if self.rect.bottom + 11 <= HEIGHT else self.rect.top - 9
        pygame.draw.rect(surface, WOOD_DARK, (bar_x - 1, bar_y - 1, bar_w + 2, bar_h + 2), border_radius=1)

        ready_ratio = (
            1.0
            if self.smash_cooldown_max <= 0.0
            else 1.0 - (self.smash_cooldown / self.smash_cooldown_max)
        )
        ready_ratio = _clamp(ready_ratio, 0.0, 1.0)
        fill_w = int(round(bar_w * ready_ratio))
        if fill_w > 0:
            fill_color = BRASS_LIGHT if ready_ratio >= 0.99 else accent
            pygame.draw.rect(surface, fill_color, (bar_x, bar_y, fill_w, bar_h), border_radius=1)


class Ball:
    def __init__(
        self,
        x: float,
        y: float,
        vx: float,
        vy: float,
        radius: int,
        pot: int,
        raw_image: pygame.Surface | None = None,
        is_credit: bool = False,
        serve_delay: float = SERVE_DELAY,
    ):
        self.x = float(x)
        self.y = float(y)
        self.vx = float(vx)
        self.vy = float(vy)
        self.radius = int(radius)
        self.pot = int(pot)
        self.spin = 0.0
        self.angle = 0.0
        self.is_credit = is_credit
        self.is_smashed = False
        self.rally_hits = 0
        self.serve_timer = float(serve_delay)
        self.squash_timer = 0.0
        self.tax_cooldowns: dict[int, float] = {}
        self.trail: list[tuple[float, float, bool]] = []
        self._trail_accum = 0.0

        self.sprite: pygame.Surface | None = None
        if raw_image is not None:
            size = (self.radius * 2, self.radius * 2)
            self.sprite = pygame.transform.smoothscale(raw_image, size)
            if self.is_credit:
                self.sprite = tint_surface(self.sprite, (255, 215, 130))

        self.rect = pygame.Rect(
            int(round(self.x - self.radius)),
            int(round(self.y - self.radius)),
            self.radius * 2,
            self.radius * 2,
        )

    def _sync_rect(self) -> None:
        self.rect.center = (int(round(self.x)), int(round(self.y)))

    def tick_timers(self, dt: float) -> None:
        if self.serve_timer > 0.0:
            self.serve_timer = max(0.0, self.serve_timer - dt)
        if self.squash_timer > 0.0:
            self.squash_timer = max(0.0, self.squash_timer - dt)
        expired = [k for k, v in self.tax_cooldowns.items() if v - dt <= 0.0]
        for k in expired:
            del self.tax_cooldowns[k]
        for k in list(self.tax_cooldowns):
            self.tax_cooldowns[k] -= dt

    def update_substep(self, dt: float) -> bool:
        """Продвигает мяч на dt. Возвращает True при отскоке от верхней/нижней стены."""
        if self.serve_timer > 0.0:
            return False

        self.vy += self.spin * 180.0 * dt
        max_vy = max(140.0, abs(self.vx) * 1.35)
        self.vy = _clamp(self.vy, -max_vy, max_vy)

        self.x += self.vx * dt
        self.y += self.vy * dt
        self.angle = (self.angle + (self.spin * 180.0 + self.vx * 0.28) * dt) % 360.0

        self._trail_accum += dt
        if self._trail_accum >= 0.016:
            self._trail_accum = 0.0
            self.trail.append((self.x, self.y, self.is_smashed))
            if len(self.trail) > 12:
                self.trail.pop(0)

        wall_hit = False
        top_limit = HUD_HEIGHT + self.radius
        bottom_limit = HEIGHT - self.radius
        if self.y <= top_limit:
            self.y = float(top_limit)
            self.vy = abs(self.vy)
            self.squash_timer = 0.09
            wall_hit = True
        elif self.y >= bottom_limit:
            self.y = float(bottom_limit)
            self.vy = -abs(self.vy)
            self.squash_timer = 0.09
            wall_hit = True

        self._sync_rect()
        return wall_hit

    def handle_paddle_collision(self, paddle: Paddle) -> tuple[bool, bool]:
        """Обрабатывает удар о ракетку. Возвращает (попадание, был_ли_смэш)."""
        if self.serve_timer > 0.0:
            return False, False
        if paddle.side == "left" and self.vx >= 0.0:
            return False, False
        if paddle.side == "right" and self.vx <= 0.0:
            return False, False
        if not self.rect.colliderect(paddle.rect):
            return False, False

        if paddle.side == "left":
            self.x = float(paddle.rect.right + self.radius)
            dir_sign = 1.0
        else:
            self.x = float(paddle.rect.left - self.radius)
            dir_sign = -1.0

        was_smash = paddle.is_smashing
        rel = _clamp((self.y - paddle.rect.centery) / max(1.0, paddle.height / 2.0), -1.0, 1.0)
        max_angle = math.radians(52.0)
        bounce_angle = rel * max_angle

        cur_speed = math.hypot(self.vx, self.vy)
        cur_speed = max(BASE_BALL_SPEED, cur_speed)
        mult = 1.38 if was_smash else 1.09
        new_speed = min(MAX_BALL_SPEED, cur_speed * mult)

        self.vx = dir_sign * new_speed * math.cos(bounce_angle)
        self.vy = new_speed * math.sin(bounce_angle)
        self.spin = _clamp(paddle.vy / 420.0, -1.4, 1.4)

        self.rally_hits += 1
        self.squash_timer = 0.12
        pot_cap = MAX_CREDIT_POT if self.is_credit else MAX_RALLY_POT
        if was_smash:
            self.pot = min(pot_cap, _round_pot(self.pot * 2.0))
            self.is_smashed = True
        else:
            bonus = 150 if self.is_credit else 350
            self.pot = min(pot_cap, _round_pot(self.pot + bonus))
            self.is_smashed = False

        self._sync_rect()
        return True, was_smash

    def predict_trajectory(self, target_x: float, max_steps: int = 420) -> list[tuple[float, float]]:
        """Симулирует будущий путь мяча с отскоками от стен до target_x."""
        if abs(self.vx) < 1e-3:
            return [(self.x, self.y)]
        if (target_x - self.x) * self.vx <= 0:
            return [(self.x, self.y)]

        sx, sy = self.x, self.y
        svx, svy = self.vx, self.vy
        dt = 0.008
        points: list[tuple[float, float]] = [(sx, sy)]
        top_limit = HUD_HEIGHT + self.radius
        bottom_limit = HEIGHT - self.radius

        for step in range(max_steps):
            svy += self.spin * 180.0 * dt
            max_vy = max(140.0, abs(svx) * 1.35)
            svy = _clamp(svy, -max_vy, max_vy)
            sx += svx * dt
            sy += svy * dt
            if sy <= top_limit:
                sy = float(top_limit)
                svy = abs(svy)
                points.append((sx, sy))
            elif sy >= bottom_limit:
                sy = float(bottom_limit)
                svy = -abs(svy)
                points.append((sx, sy))
            elif step % 4 == 0:
                points.append((sx, sy))

            if (svx > 0 and sx >= target_x) or (svx < 0 and sx <= target_x):
                points.append((target_x, sy))
                break

        return points

    def draw(self, surface: pygame.Surface) -> None:
        total = len(self.trail)
        for idx, (tx, ty, was_smashed) in enumerate(self.trail):
            frac = (idx + 1) / max(1, total)
            r = max(3, int(self.radius * (0.25 + 0.52 * frac)))
            color = ORANGE_FIRE if was_smashed else (178, 52, 46)
            alpha = int(125 * frac) if was_smashed else int(65 * frac)
            trail_surf = pygame.Surface((r * 2, r * 2), pygame.SRCALPHA)
            pygame.draw.circle(trail_surf, (*color, alpha), (r, r), r)
            surface.blit(trail_surf, (int(tx - r), int(ty - r)))

        # Тень шара на зелёном сукне
        pygame.draw.circle(
            surface,
            SHADOW_FELT,
            (int(round(self.x + 4)), int(round(self.y + 5))),
            self.radius,
        )

        if self.is_smashed:
            pygame.draw.circle(
                surface,
                BRASS_LIGHT,
                (int(round(self.x)), int(round(self.y))),
                self.radius + 4,
                width=2,
            )

        if self.sprite is not None:
            rotated = pygame.transform.rotate(self.sprite, -self.angle)
            if self.squash_timer > 0.0:
                w, h = rotated.get_size()
                rotated = pygame.transform.smoothscale(
                    rotated, (max(8, int(w * 1.12)), max(8, int(h * 0.90)))
                )
            draw_rect = rotated.get_rect(center=(int(round(self.x)), int(round(self.y))))
            surface.blit(rotated, draw_rect)
        else:
            fallback_color = GOLD if self.is_credit else RED_HOT
            pygame.draw.circle(
                surface, fallback_color, (int(round(self.x)), int(round(self.y))), self.radius
            )

        if self.is_credit:
            pygame.draw.circle(
                surface, BRASS_LIGHT, (int(round(self.x)), int(round(self.y))), self.radius + 1, width=2
            )

        if self.pot >= 5000:
            pot_color = ORANGE_FIRE
        elif self.pot >= 2500:
            pot_color = BRASS_LIGHT
        else:
            pot_color = PAPER

        font = get_mono_font(15, bold=True)
        label = f"КРЕДИТ {format_rub(self.pot)}" if self.is_credit else format_rub(self.pot)
        text_surf = font.render(label, True, pot_color)
        shadow_surf = font.render(label, True, INK_DARK)
        tx = int(_clamp(self.x - text_surf.get_width() / 2.0, 6.0, WIDTH - text_surf.get_width() - 6.0))
        ty = int(self.y - self.radius - text_surf.get_height() - 6)
        if ty < HUD_HEIGHT + 4:
            ty = int(self.y + self.radius + 6)
        surface.blit(shadow_surf, (tx + 2, ty + 2))
        surface.blit(text_surf, (tx, ty))


class ShieldBlock:
    """Золотой блок «Оффшор» позади ракетки, принимающий один удар на себя."""

    def __init__(self, side: str, y: float, height: int):
        self.side = side
        self.width = 10
        self.height = int(height)
        x = 5 if side == "left" else WIDTH - 5 - self.width
        self.rect = pygame.Rect(x, int(round(y)), self.width, self.height)
        self.alive = True

    def check_ball(self, ball: Ball) -> bool:
        if not self.alive or ball.serve_timer > 0.0:
            return False
        if self.side == "left" and ball.vx >= 0.0:
            return False
        if self.side == "right" and ball.vx <= 0.0:
            return False
        if not ball.rect.colliderect(self.rect):
            return False

        if self.side == "left":
            ball.x = float(self.rect.right + ball.radius)
            ball.vx = abs(ball.vx)
        else:
            ball.x = float(self.rect.left - ball.radius)
            ball.vx = -abs(ball.vx)
        ball.squash_timer = 0.1
        ball._sync_rect()
        self.alive = False
        return True

    def draw(self, surface: pygame.Surface) -> None:
        if not self.alive:
            return
        pygame.draw.rect(surface, SHADOW_FELT, self.rect.move(3, 4), border_radius=2)
        pygame.draw.rect(surface, GOLD, self.rect, border_radius=2)
        pygame.draw.line(
            surface,
            BRASS_LIGHT,
            (self.rect.left + 2, self.rect.top + 2),
            (self.rect.left + 2, self.rect.bottom - 3),
            2,
        )
        pygame.draw.rect(surface, INK_DARK, self.rect, width=1, border_radius=2)


class TaxZone:
    """Патрулирующая зона «Налоговая» в центре поля."""

    def __init__(self, x_offset: float = 0.0, phase: float = 0.0):
        self.width = 58
        self.height = 96
        self.x = WIDTH / 2.0 - self.width / 2.0 + x_offset
        play_top = HUD_HEIGHT + 24
        play_bottom = HEIGHT - 24 - self.height
        span = max(20.0, play_bottom - play_top)
        self.y = play_top + (phase % 1.0) * span
        self.vy = 135.0 if int(phase * 10) % 2 == 0 else -135.0
        self.flash_timer = 0.0
        self.rect = pygame.Rect(int(self.x), int(self.y), self.width, self.height)

    def update(self, dt: float) -> None:
        self.y += self.vy * dt
        top_limit = HUD_HEIGHT + 16
        bottom_limit = HEIGHT - 16 - self.height
        if self.y <= top_limit:
            self.y = float(top_limit)
            self.vy = abs(self.vy)
        elif self.y >= bottom_limit:
            self.y = float(bottom_limit)
            self.vy = -abs(self.vy)
        if self.flash_timer > 0.0:
            self.flash_timer = max(0.0, self.flash_timer - dt)
        self.rect.y = int(round(self.y))

    def check_ball(self, ball: Ball, rng: random.Random | None = None) -> int:
        if ball.serve_timer > 0.0:
            return 0
        key = id(ball)
        if key in ball.tax_cooldowns:
            return 0
        if not ball.rect.colliderect(self.rect):
            return 0

        r = rng if rng is not None else random
        ball.tax_cooldowns[key] = 0.35
        old_pot = ball.pot
        new_pot = max(100, _round_pot(old_pot * 0.7))
        lost = max(0, old_pot - new_pot)
        ball.pot = new_pot

        speed = math.hypot(ball.vx, ball.vy)
        dir_x = 1.0 if ball.vx >= 0 else -1.0
        angle = r.uniform(-0.68, 0.68)
        ball.vx = dir_x * speed * math.cos(angle)
        ball.vy = speed * math.sin(angle)
        ball.spin = r.uniform(-0.8, 0.8)
        ball.squash_timer = 0.1
        self.flash_timer = 0.22
        return lost

    def draw(self, surface: pygame.Surface) -> None:
        pygame.draw.rect(surface, SHADOW_FELT, self.rect.move(4, 5), border_radius=2)
        fill_col = (186, 46, 48) if self.flash_timer > 0.0 else (145, 34, 38)
        pygame.draw.rect(surface, fill_col, self.rect, border_radius=2)
        pygame.draw.rect(surface, INK_DARK, self.rect, width=2, border_radius=2)
        pygame.draw.rect(surface, BRASS, self.rect.inflate(-6, -6), width=1, border_radius=1)

        font_title = get_serif_font(11, bold=True)
        font_sub = get_mono_font(13, bold=True)
        t1 = font_title.render("НАЛОГ", True, PAPER)
        t2 = font_sub.render("-30%", True, BRASS_LIGHT)
        surface.blit(t1, (self.rect.centerx - t1.get_width() // 2, self.rect.centery - 16))
        surface.blit(t2, (self.rect.centerx - t2.get_width() // 2, self.rect.centery + 2))


class Particle:
    def __init__(
        self,
        x: float,
        y: float,
        vx: float,
        vy: float,
        color: tuple[int, int, int],
        radius: float = 3.5,
        life: float = 0.45,
    ):
        self.x = x
        self.y = y
        self.vx = vx
        self.vy = vy
        self.color = color
        self.radius = radius
        self.life = life
        self.max_life = life

    def update(self, dt: float) -> bool:
        self.life -= dt
        if self.life <= 0.0:
            return False
        self.x += self.vx * dt
        self.y += self.vy * dt
        self.vx *= max(0.0, 1.0 - 2.6 * dt)
        self.vy *= max(0.0, 1.0 - 2.6 * dt)
        return True

    def draw(self, surface: pygame.Surface) -> None:
        alpha = int(255 * _clamp(self.life / max(0.01, self.max_life), 0.0, 1.0))
        r = max(1, int(round(self.radius * (0.4 + 0.6 * (self.life / max(0.01, self.max_life))))))
        s = pygame.Surface((r * 2, r * 2), pygame.SRCALPHA)
        pygame.draw.circle(s, (*self.color, alpha), (r, r), r)
        surface.blit(s, (int(self.x - r), int(self.y - r)))


class FloatingText:
    def __init__(
        self,
        x: float,
        y: float,
        text: str,
        color: tuple[int, int, int],
        life: float = 1.0,
        size: int = 18,
    ):
        self.x = x
        self.y = y
        self.text = text
        self.color = color
        self.life = life
        self.max_life = life
        self.size = size

    def update(self, dt: float) -> bool:
        self.life -= dt
        if self.life <= 0.0:
            return False
        self.y -= 38.0 * dt
        return True

    def draw(self, surface: pygame.Surface) -> None:
        alpha = int(255 * _clamp(self.life / max(0.01, self.max_life), 0.0, 1.0))
        font = get_mono_font(self.size, bold=True)
        surf = font.render(self.text, True, self.color)
        shad = font.render(self.text, True, INK_DARK)
        surf.set_alpha(alpha)
        shad.set_alpha(alpha)
        tx = int(_clamp(self.x - surf.get_width() / 2.0, 8.0, WIDTH - surf.get_width() - 8.0))
        ty = int(self.y)
        surface.blit(shad, (tx + 2, ty + 2))
        surface.blit(surf, (tx, ty))


def spawn_burst(
    particles: list[Particle],
    x: float,
    y: float,
    color: tuple[int, int, int],
    count: int = 14,
    speed: float = 240.0,
) -> None:
    for _ in range(count):
        ang = random.uniform(0.0, math.tau)
        spd = random.uniform(speed * 0.35, speed)
        particles.append(
            Particle(
                x,
                y,
                math.cos(ang) * spd,
                math.sin(ang) * spd,
                color,
                radius=random.uniform(2.5, 5.0),
                life=random.uniform(0.28, 0.55),
            )
        )


class BotAI:
    """ИИ-соперник «Банкир» на правой ракетке."""

    def __init__(self, rng: random.Random | None = None):
        self.rng = rng if rng is not None else random.Random()
        self.aim_error = 0.0
        self.edge_bias = 0.0
        self.reaction_timer = 0.0
        self.will_smash = False
        self._last_vy_sign = 0
        self.target_y = (HUD_HEIGHT + HEIGHT) / 2.0

    def on_ball_hit(
        self,
        bot_has_insider: bool,
        rally_hits: int = 0,
        was_smashed: bool = False,
    ) -> None:
        self._last_vy_sign = 0
        base_delay = self.rng.uniform(0.14, 0.24) + (0.06 if was_smashed else 0.0)
        self.reaction_timer = base_delay * (0.70 if bot_has_insider else 1.0)

        base_spread = 18.0 if rally_hits <= 2 else (28.0 + min(30.0, (rally_hits - 2) * 5.0))
        smash_spread = (16.0 if bot_has_insider else 32.0) if was_smashed else 0.0
        total_spread = (base_spread * (0.65 if bot_has_insider else 1.0)) + smash_spread

        self.aim_error = self.rng.uniform(-total_spread, total_spread)
        self.edge_bias = self.rng.uniform(-0.30, 0.30)
        self.will_smash = self.rng.random() < (0.18 if was_smashed else 0.12)

    def _predict_arrival_y(self, ball: Ball, target_x: float) -> float:
        if ball.vx <= 1.0:
            return ball.y
        t = (target_x - ball.x) / ball.vx
        if t <= 0.0:
            return ball.y

        raw_y = ball.y + ball.vy * t
        top = HUD_HEIGHT + ball.radius
        bottom = HEIGHT - ball.radius
        span = max(1.0, bottom - top)
        norm = (raw_y - top) % (2.0 * span)
        if norm <= span:
            return top + norm
        return bottom - (norm - span)

    def update(
        self,
        paddle: Paddle,
        balls: list[Ball],
        dt: float,
        bot_has_insider: bool = False,
    ) -> bool:
        """Двигает правую ракетку и возвращает True, если бот сделал смэш."""
        self.reaction_timer = max(0.0, self.reaction_timer - dt)
        incoming = [b for b in balls if b.vx > 0.0 and b.serve_timer <= 0.0]
        smashed_now = False
        speed_scale = 0.45

        if incoming:
            urgent = min(incoming, key=lambda b: max(0.0, (paddle.base_x - b.x) / max(1.0, b.vx)))
            sight_x = WIDTH * (0.28 if bot_has_insider else 0.36)

            cur_sign = 1 if urgent.vy >= 0.0 else -1
            if self._last_vy_sign != 0 and cur_sign != self._last_vy_sign:
                self.reaction_timer = max(
                    self.reaction_timer, 0.08 if bot_has_insider else 0.12
                )
            self._last_vy_sign = cur_sign

            if self.reaction_timer > 0.0:
                speed_scale = 0.14
            elif urgent.x < sight_x:
                center_y = (HUD_HEIGHT + HEIGHT) / 2.0
                self.target_y = _clamp(
                    center_y + (urgent.y - center_y) * 0.40,
                    HUD_HEIGHT + paddle.height / 2.0,
                    HEIGHT - paddle.height / 2.0,
                )
                speed_scale = 0.32
            else:
                pred_weight = 0.50 if bot_has_insider else 0.24
                base_scale = 0.62 if bot_has_insider else 0.54
                predicted_y = self._predict_arrival_y(urgent, paddle.base_x)
                blended = (1.0 - pred_weight) * urgent.y + pred_weight * predicted_y

                desired = blended + self.aim_error - self.edge_bias * (paddle.height * 0.25)
                self.target_y = _clamp(
                    desired, HUD_HEIGHT + paddle.height / 2.0, HEIGHT - paddle.height / 2.0
                )
                speed_scale = max(0.42, base_scale - max(0, urgent.rally_hits - 5) * 0.025)

            dist_x = paddle.rect.left - urgent.rect.right
            if (
                self.will_smash
                and 0.0 <= dist_x <= 28.0
                and abs(urgent.y - paddle.rect.centery) <= paddle.height * 0.45
                and paddle.smash_cooldown <= 0.0
            ):
                smashed_now = paddle.trigger_smash()
                self.will_smash = False
        else:
            self._last_vy_sign = 0
            self.target_y = (HUD_HEIGHT + HEIGHT) / 2.0
            speed_scale = 0.45

        diff = self.target_y - paddle.rect.centery
        deadzone = 8.0
        if abs(diff) <= deadzone:
            paddle.move_by(0.0, dt)
        else:
            direction = 1.0 if diff > 0.0 else -1.0
            paddle.move_by(direction, dt, speed_scale=speed_scale)

        return smashed_now

    def choose_card(
        self,
        choices: list[CardDef],
        bot_capital: int,
        player_capital: int,
    ) -> CardDef:
        def score_card(card: CardDef) -> float:
            s = self.rng.uniform(0.0, 1.5)
            if card.id == "offshore" and bot_capital <= 5000:
                s += 4.0
            elif card.id == "cashback":
                s += 2.6
            elif card.id == "inflation" and bot_capital >= player_capital:
                s += 2.4
            elif card.id == "insider":
                s += 2.2
            elif card.id == "tax_zone":
                s += 1.8
            elif card.id == "long_ruble":
                s += 1.6 if bot_capital >= 7000 else -1.0
            return s

        return max(choices, key=score_card)
