import array
import math
from pathlib import Path
import random

import pygame

from config import MUSIC_DIR, MUSIC_END_EVENT, SOUND_DIR

SAMPLE_RATE = 44100
PREFERRED_TRACK_ORDER = ("La-Segretaria", "Crazy-Beat", "I-Feel-Love")


def _synth_tone(
    freq_start: float,
    freq_end: float,
    duration: float,
    volume: float = 0.28,
    wave: str = "sine",
) -> pygame.mixer.Sound:
    """Синтезирует короткий стерео-звук 16-bit PCM без внешних аудиофайлов."""
    count = max(1, int(SAMPLE_RATE * duration))
    buf = array.array("h")
    phase = 0.0
    max_amp = int(32767 * max(0.0, min(1.0, volume)))

    for i in range(count):
        t = i / count
        freq = freq_start + (freq_end - freq_start) * t
        phase += 2.0 * math.pi * freq / SAMPLE_RATE

        attack = min(1.0, i / max(1, int(SAMPLE_RATE * 0.008)))
        decay = (1.0 - t) ** 1.6
        env = attack * decay

        if wave == "square":
            sample_val = 1.0 if math.sin(phase) >= 0.0 else -1.0
        elif wave == "saw":
            sample_val = 2.0 * ((phase / (2.0 * math.pi)) % 1.0) - 1.0
        elif wave == "triangle":
            p = (phase / (2.0 * math.pi)) % 1.0
            sample_val = 4.0 * p if p < 0.25 else (2.0 - 4.0 * p if p < 0.75 else -4.0 + 4.0 * p)
        else:
            sample_val = math.sin(phase)

        sample = int(max_amp * env * sample_val)
        buf.append(sample)
        buf.append(sample)

    return pygame.mixer.Sound(buffer=buf)


def _concat_tones(specs: list[tuple[float, float, float, float, str]]) -> pygame.mixer.Sound:
    """Склеивает несколько нот в один стерео-буфер для аккордов и арпеджио."""
    buf = array.array("h")
    for freq_start, freq_end, duration, volume, wave in specs:
        count = max(1, int(SAMPLE_RATE * duration))
        phase = 0.0
        max_amp = int(32767 * max(0.0, min(1.0, volume)))
        for i in range(count):
            t = i / count
            freq = freq_start + (freq_end - freq_start) * t
            phase += 2.0 * math.pi * freq / SAMPLE_RATE
            attack = min(1.0, i / max(1, int(SAMPLE_RATE * 0.006)))
            env = attack * ((1.0 - t) ** 1.4)
            if wave == "square":
                s = 1.0 if math.sin(phase) >= 0 else -1.0
            elif wave == "triangle":
                p = (phase / (2.0 * math.pi)) % 1.0
                s = 4.0 * p if p < 0.25 else (2.0 - 4.0 * p if p < 0.75 else -4.0 + 4.0 * p)
            else:
                s = math.sin(phase)
            sample = int(max_amp * env * s)
            buf.append(sample)
            buf.append(sample)
    return pygame.mixer.Sound(buffer=buf)


class SoundManager:
    """Звуковой движок: реальные SFX, последовательный саундтрек и запасной синтез."""

    def __init__(self, rng: random.Random | None = None):
        self.rng = rng if rng is not None else random.Random()
        self.muted = False
        self.enabled = False
        self.ducked = False

        self.tracks: list[Path] = []
        self.track_index = 0
        self._music_started = False
        self._music_paused_for_end = False
        self._suppress_end_event = 0

        self._hit_sounds: list[pygame.mixer.Sound] = []
        self._synth_hit_sounds: list[pygame.mixer.Sound] = []
        self._last_hit_idx = -1

        self._woosh_sounds: list[pygame.mixer.Sound] = []
        self._last_woosh_idx = -1

        self._wall_sounds: list[pygame.mixer.Sound] = []
        self._last_wall_idx = -1

        self._shield_sounds: list[pygame.mixer.Sound] = []
        self._last_shield_idx = -1

        self._goal_lose_sounds: list[pygame.mixer.Sound] = []
        self._last_goal_lose_idx = -1

        self._wall: pygame.mixer.Sound | None = None
        self._smash_sound: pygame.mixer.Sound | None = None
        self._synth_smash: pygame.mixer.Sound | None = None
        self._goal_win: pygame.mixer.Sound | None = None
        self._goal_lose: pygame.mixer.Sound | None = None
        self._tax: pygame.mixer.Sound | None = None
        self._shield: pygame.mixer.Sound | None = None
        self._card: pygame.mixer.Sound | None = None
        self._cashback: pygame.mixer.Sound | None = None
        self._match_win: pygame.mixer.Sound | None = None
        self._match_lose: pygame.mixer.Sound | None = None

        self._init_mixer()

    def _load_clip(self, path: Path, volume: float) -> pygame.mixer.Sound | None:
        if not path.exists():
            return None
        try:
            snd = pygame.mixer.Sound(str(path))
            snd.set_volume(volume)
            return snd
        except pygame.error:
            return None

    def _discover_tracks(self) -> list[Path]:
        if not MUSIC_DIR.exists():
            return []
        files = [
            p for p in MUSIC_DIR.iterdir()
            if p.is_file() and p.suffix.lower() in (".mp3", ".ogg", ".wav")
        ]
        order_map = {name: i for i, name in enumerate(PREFERRED_TRACK_ORDER)}
        files.sort(key=lambda p: (0, order_map[p.stem]) if p.stem in order_map else (1, p.stem.lower()))
        return files

    @property
    def current_track_name(self) -> str:
        if not self.tracks:
            return "Без музыки"
        stem = self.tracks[self.track_index].stem
        return stem.replace("-", " ").replace("_", " ")

    def _init_mixer(self) -> None:
        try:
            if not pygame.mixer.get_init():
                pygame.mixer.init(frequency=SAMPLE_RATE, size=-16, channels=2, buffer=1024)

            self.tracks = self._discover_tracks()
            pygame.mixer.music.set_endevent(MUSIC_END_EVENT)

            # 6 деревянных отбивов мяча + запасной синтез
            for i in range(1, 7):
                clip = self._load_clip(SOUND_DIR / f"wood hit {i}.wav", 0.55)
                if clip is not None:
                    self._hit_sounds.append(clip)

            for step in range(10):
                base_freq = 320.0 * (1.07 ** step)
                self._synth_hit_sounds.append(
                    _synth_tone(base_freq, base_freq * 1.15, 0.065, 0.22, "triangle")
                )

            # 4 звука замаха (смэш)
            for i in range(1, 5):
                clip = self._load_clip(SOUND_DIR / f"woosh {i}.wav", 0.42)
                if clip is not None:
                    self._woosh_sounds.append(clip)

            # 4 звука отскока от борта стола
            for i in range(1, 5):
                clip = self._load_clip(SOUND_DIR / f"table{i}.wav", 0.45)
                if clip is not None:
                    self._wall_sounds.append(clip)

            # 5 металлических ударов о золотой щит «Оффшор»
            for i in range(1, 6):
                clip = self._load_clip(SOUND_DIR / f"metal hit {i}.wav", 0.50)
                if clip is not None:
                    self._shield_sounds.append(clip)

            # 4 «кхм-кхм» при пропуске мяча в раунде
            for i in range(1, 5):
                clip = self._load_clip(SOUND_DIR / f"ahem {i}.wav", 0.60)
                if clip is not None:
                    self._goal_lose_sounds.append(clip)

            self._wall = _synth_tone(240.0, 190.0, 0.04, 0.14, "sine")
            self._synth_smash = _concat_tones([
                (160.0, 85.0, 0.055, 0.34, "square"),
                (520.0, 880.0, 0.11, 0.26, "triangle"),
            ])
            self._smash_sound = self._load_clip(SOUND_DIR / "cash_register2.mp3", 0.55)

            self._goal_win = self._load_clip(SOUND_DIR / "cash_register.mp3", 0.55)
            if self._goal_win is None:
                self._goal_win = _concat_tones([
                    (523.25, 523.25, 0.075, 0.24, "triangle"),
                    (659.25, 659.25, 0.075, 0.24, "triangle"),
                    (783.99, 1046.5, 0.16, 0.28, "triangle"),
                ])

            self._goal_lose = _concat_tones([
                (392.0, 349.23, 0.09, 0.24, "saw"),
                (293.66, 196.0, 0.18, 0.26, "saw"),
            ])

            self._tax = self._load_clip(SOUND_DIR / "splat.mp3", 0.55)
            if self._tax is None:
                self._tax = _synth_tone(180.0, 130.0, 0.14, 0.22, "saw")

            self._shield = _concat_tones([
                (920.0, 1280.0, 0.045, 0.22, "square"),
                (640.0, 420.0, 0.08, 0.18, "triangle"),
            ])

            self._card = self._load_clip(SOUND_DIR / "pokerchips.mp3", 0.50)
            if self._card is None:
                self._card = _concat_tones([
                    (587.33, 587.33, 0.05, 0.2, "sine"),
                    (880.0, 880.0, 0.09, 0.22, "sine"),
                ])

            self._cashback = self._load_clip(SOUND_DIR / "pokerchips.mp3", 0.30)
            self._match_win = self._load_clip(SOUND_DIR / "win.mp3", 0.45)
            self._match_lose = self._load_clip(SOUND_DIR / "loser.mp3", 0.55)

            self.enabled = True
        except pygame.error:
            self.enabled = False

    def _apply_music_volume(self) -> None:
        if not self.enabled:
            return
        try:
            vol = 0.0 if self.muted else (0.16 if self.ducked else 0.34)
            pygame.mixer.music.set_volume(vol)
        except pygame.error:
            pass

    def set_music_ducked(self, ducked: bool) -> None:
        self.ducked = ducked
        self._apply_music_volume()

    def start_music(self) -> None:
        if not self.enabled or not self.tracks:
            return
        self.play_track(self.track_index, suppress_end=False)

    def play_track(self, index: int, suppress_end: bool = True) -> str | None:
        if not self.enabled or not self.tracks:
            return None
        self.track_index = index % len(self.tracks)
        path = self.tracks[self.track_index]
        try:
            if suppress_end and self._music_started and pygame.mixer.music.get_busy():
                self._suppress_end_event += 1
                pygame.mixer.music.stop()
            pygame.mixer.music.load(str(path))
            self._apply_music_volume()
            pygame.mixer.music.play(loops=0)
            self._music_started = True
            if self.muted or self._music_paused_for_end:
                pygame.mixer.music.pause()
            return self.current_track_name
        except pygame.error:
            return None

    def next_track(self) -> str | None:
        if not self.enabled or not self.tracks:
            return None
        self._music_paused_for_end = False
        return self.play_track((self.track_index + 1) % len(self.tracks), suppress_end=True)

    def handle_music_end(self) -> str | None:
        if not self.enabled or not self.tracks:
            return None
        if self._suppress_end_event > 0:
            self._suppress_end_event -= 1
            return None
        if self.muted or self._music_paused_for_end:
            return None
        return self.play_track((self.track_index + 1) % len(self.tracks), suppress_end=False)

    def toggle_mute(self) -> bool:
        self.muted = not self.muted
        if self.enabled and self.tracks:
            try:
                if self.muted:
                    pygame.mixer.music.set_volume(0.0)
                    pygame.mixer.music.pause()
                else:
                    self._apply_music_volume()
                    if not self._music_paused_for_end:
                        if self._music_started:
                            pygame.mixer.music.unpause()
                        else:
                            self.start_music()
            except pygame.error:
                pass
        return self.muted

    def _play(self, sound: pygame.mixer.Sound | None, maxtime: int = 0) -> None:
        if not self.enabled or self.muted or sound is None:
            return
        try:
            sound.play(maxtime=maxtime)
        except pygame.error:
            pass

    def _pick_random_clip(self, clips: list[pygame.mixer.Sound], last_attr: str) -> pygame.mixer.Sound | None:
        if not clips:
            return None
        if len(clips) == 1:
            setattr(self, last_attr, 0)
            return clips[0]
        last_idx = getattr(self, last_attr)
        choices = [i for i in range(len(clips)) if i != last_idx]
        idx = self.rng.choice(choices)
        setattr(self, last_attr, idx)
        return clips[idx]

    def play_hit(self, rally_hits: int) -> None:
        if self._hit_sounds:
            self._play(self._pick_random_clip(self._hit_sounds, "_last_hit_idx"))
            return
        if self._synth_hit_sounds:
            idx = max(0, min(len(self._synth_hit_sounds) - 1, rally_hits - 1))
            self._play(self._synth_hit_sounds[idx])

    def play_woosh(self) -> None:
        self._play(self._pick_random_clip(self._woosh_sounds, "_last_woosh_idx"))

    def play_wall(self) -> None:
        if self._wall_sounds:
            self._play(self._pick_random_clip(self._wall_sounds, "_last_wall_idx"))
        else:
            self._play(self._wall)

    def play_smash(self) -> None:
        if self._hit_sounds:
            self._play(self._pick_random_clip(self._hit_sounds, "_last_hit_idx"))
        if self._smash_sound is not None:
            self._play(self._smash_sound, maxtime=1500)
        else:
            self._play(self._synth_smash)

    def play_goal(self, player_scored: bool) -> None:
        if player_scored:
            self._play(self._goal_win, maxtime=2200)
        elif self._goal_lose_sounds:
            self._play(self._pick_random_clip(self._goal_lose_sounds, "_last_goal_lose_idx"))
        else:
            self._play(self._goal_lose)

    def play_tax(self) -> None:
        self._play(self._tax)

    def play_shield(self) -> None:
        if self._shield_sounds:
            self._play(self._pick_random_clip(self._shield_sounds, "_last_shield_idx"), maxtime=1200)
        else:
            self._play(self._shield)

    def play_card(self) -> None:
        self._play(self._card)

    def play_cashback(self) -> None:
        self._play(self._cashback, maxtime=700)

    def play_match_end(self, player_won: bool) -> None:
        if not self.enabled:
            return
        self._music_paused_for_end = True
        try:
            pygame.mixer.music.pause()
            if self._match_win is not None:
                self._match_win.stop()
            if self._match_lose is not None:
                self._match_lose.stop()
        except pygame.error:
            pass
        if not self.muted:
            clip = self._match_win if player_won else self._match_lose
            if clip is not None:
                self._play(clip)
            else:
                self.play_goal(player_won)

    def stop_match_end(self) -> None:
        if not self.enabled:
            return
        try:
            if self._match_win is not None:
                self._match_win.stop()
            if self._match_lose is not None:
                self._match_lose.stop()
            self._music_paused_for_end = False
            if not self.muted and self.tracks:
                if self._music_started:
                    pygame.mixer.music.unpause()
                else:
                    self.start_music()
        except pygame.error:
            pass
