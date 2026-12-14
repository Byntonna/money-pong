# Paddle

Простая аркадная игра в настольный теннис на Python и Pygame. Вы играете ракеткой против бота, зарабатываете и тратите капитал, выбираете бонусные карты между розыгрышами.
![Начальный экран](slides_assets/title.png)

## Запуск

### Linux / macOS

```bash
python -m venv .venv
source .venv/bin/activate
pip install pygame-ce
python app.py
```

### Windows

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install pygame-ce
python app.py
```

## Управление

- `W` / `S` или `↑` / `↓` — движение ракетки
- `Пробел` — ускоренный удар (смэш) и старт игры
- `1` / `2` / `3` — выбор карты
