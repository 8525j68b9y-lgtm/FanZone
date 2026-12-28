# ⚽ FanZone

Веб-платформа для футбольных болельщиков: live-матчи, чаты, прогнозы, дуэли, опросы, косметика, достижения, модерация.

Репозиторий: https://github.com/8525j68b9y-lgtm/FanZone

---

## 🤖 Инструкция для следующей нейронки (DeepSeek)

Ты продолжаешь разработку **FanZone** в паре с пользователем-новичком. Соблюдай правила:

1. **Объясняй максимально просто**, без длинной теории.
2. **Не проси пользователя искать и править код вручную.** Давай готовые блоки для вставки в терминал VS Code (`python3 - << 'EOF' ... EOF` для многострочных или `python3 -c '...'` для коротких). Блоки должны сами править файлы, компилировать (`py_compile` для .py), коммитить и пушить: `git add . && git commit -m "..." && git push`.
3. **В КАЖДОМ ответе в самом конце обязательно пиши команду запуска сервера:**
   ~~~bash
   uvicorn main:app --reload
   ~~~
4. Если пользователь застрял на `heredoc>` — скажи нажать `Ctrl+C` и дай однострочную команду или короткий скрипт.
5. Приоритет сейчас: **функции и фичи**. Красивый UI, иконки, удобство — ПОЗЖЕ.
6. Не коммить: `fanzone.db`, `.env`, `venv/`, `__pycache__/`, `backups/`.
7. Если патч не совпал с реальным кодом (`WARN`), попроси показать конкретный фрагмент (не весь файл) и подстройся.

---

## 🛠️ Стек

- Python 3.12, FastAPI, SQLAlchemy (SQLite: `fanzone.db`), Pydantic, WebSockets, httpx (async), pytest, rate limiting, логирование.
- Аутентификация: JWT (`python-jose`), bcrypt.
- Фронт: ванильный SPA в `static/` (без сборки): `index.html`, `app.js`, `style.css`, модули `league_group.js`, `match_extras.js`, `achievements_ui.js`, `chat_enhance.js`, `chat_reactions.js`, `community_ui.js`, `community_extra.js`, `live.js`.
- PWA: `static/manifest.json`, `static/sw.js`.

## 🚀 Запуск

~~~bash
source .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
python seed.py   # опционально
uvicorn main:app --reload
~~~

Сайт: http://127.0.0.1:8000  
Swagger: http://127.0.0.1:8000/docs  
Health: http://127.0.0.1:8000/api/health

---

## 📡 Источник данных: SportScore

- Базовый URL: `https://sportscore.com/api/v1/fixtures/`
- Параметры: `sport=football`, `limit` (макс **200**, больше — таймаут), `date=YYYY-MM-DD` (UTC), `status=live`.
- Поля ответа: `home`, `away`, `home_logo`, `away_logo`, `home_score`, `away_score`, `status` (live/finished/scheduled), `status_text` (`2nd half`, `Finished`, `HT`…), `live_minute` (`"90+"`, `"45+2"`, `"HT"`, `None`), `time` (ISO), `competition`, `competition_logo`, `competition_popular`, `country`.
- Особенности/ограничения:
  - `limit > 200` → `ReadTimeout`.
  - Boxing Day (26.12 UTC) — ответ слишком большой даже при `limit=200`; решается малыми `limit` (50 → 25 → 10).
  - SportScore может отдавать `status=live` для матча с `time` в будущем — нужен sanity-check (`detect_status`).
  - Лимит запросов на IP ~10 000/сутки. Синк: `live` + `today` (50/25/10) + `yesterday` (50/25) + `tomorrow` (200/100) + `day_after` (200), раз в **60 сек** (`bg_sync.py`). Следить за `429`.

## 🔄 Синхронизация (`sync_matches` в `main.py`, фоново `bg_sync.py`)

- Объединяет ответы live / yesterday / today / tomorrow / day_after (dedup по `(home, away, time)`).
- `detect_status(m)`:
  - `finished` — status in (finished, ft, …) или status_text содержит finished/ft/aet/завершён;
  - `live` — status in (live, inplay…) или `live_minute is not None`, или в status_text есть `'`/live/перерыв. Sanity-check: если kickoff в будущем → `scheduled`;
  - иначе `scheduled`.
- `parse_minute`: `"90+"` → 90; `"45+2"` → 47; `"HT"/"HALF"` → 45; `"72'"` → 72; `None` → 0. Фронт при `minute=0` показывает `● LIVE` без `0'`.
- Логотипы при обновлении не затираются пустыми значениями.

## 🏆 Тиры лиг (`_league_tier` в `main.py`)

- `LEAGUE_TIERS` — точные названия: premier league, la liga, serie a, bundesliga, ligue 1, champions league → 1; europa/conference league, championship, eredivisie, primeira liga, russian premier league, super lig, pro league, scottish premiership, austrian bundesliga, swiss super league, greek super league, danish superliga, norwegian eliteserien, swedish allsvenskan, polish ekstraklasa, czech first league, ukrainian premier league → 2; mls, brasileirao, saudi pro league, liga mx, fa cup, copa del rey, coppa italia, dfb-pokal, coupe de france, efl cup, carabao cup → 3.
- `ALLOWED_PREFIXES` — english, spanish, italian, german, french, uefa, european, dutch, portuguese, russian, turkish, belgian, scottish, austrian, swiss, greek, danish, norwegian, swedish, polish, czech, ukrainian. Префикс + `LEAGUE_TIERS[rest] ≤ 2` → тир rest.
- `BAD_WORDS` — youth, u23..u16, women, `(w)`, shield, trophy, reserve, b team, amateur, friendly, northern, southern, non-league, congo, vodacom, isthmian, counties → 99.
- `_is_top_league(league)` = `_league_tier(league) < 99`.
- `serialize_match` возвращает `is_top` и `tier`.

## 🗄️ Модели (`models.py`)

- User (+ `avatar_frame`, `nickname_color`, `special_reaction`), Match (+ `is_live`), Message (+ `is_system`, `reply_to_id`), MessageLike, MessageReaction, Ban, Community, Post, PostLike, PostComment, Report, Prediction, PlayerVote, Achievement, UserAchievement, PredictionLeague, LeagueMember, Follow, Notification, UserStreak.
- **Новые:** MatchStats (удары/владение/углы/карточки), MatchEvent (голы/карточки/замены), StatPrediction (прогнозы на статистику), Duel (1v1), Poll + PollVote (опросы), UserCosmetic (косметика).

## 🔌 Ключевые эндпоинты

- Матчи: `GET /api/matches` (limit≤800, сортировка tier → статус → время), `GET /api/matches/{id}`, `GET /api/matches/{id}/stats` (form_home/away, h2h, table, stats), `GET /api/matches/{id}/events`, `POST /api/admin/matches/{id}/events` (admin).
- Прогнозы: `POST /api/matches/{id}/prediction`, `GET /api/matches/{id}/prediction/me`, `GET /api/matches/{id}/predictions`, `GET /api/matches/{id}/prediction-stats`; `POST /api/matches/{id}/stat-prediction` (market: btts / total_over_2_5 / corners_over_9_5 / cards_over_3_5), `GET .../stat-predictions/me`, `GET .../stat-predictions/summary`.
- Дуэли: `POST /api/duels`, `POST /api/duels/{id}/accept|decline`, `GET /api/duels/my`, `GET /api/duels/{id}`. Авто-расчёт при finished, победителю +5 репутации.
- Опросы: `POST /api/matches/{id}/polls` (admin), `POST /api/polls/{id}/vote`, `GET /api/matches/{id}/polls`, `POST /api/polls/{id}/close` (admin).
- Косметика: `GET /api/cosmetics/catalog`, `POST /api/cosmetics/{code}/buy|equip`, `POST /api/cosmetics/unequip/{slot}`. Каталог: frame_gold, frame_fire, nick_red, nick_gold, react_goat, react_crown.
- Голосование «Лучший игрок»: `POST /api/matches/{id}/vote` (`{player_name}`), `GET /api/matches/{id}/vote/me`, `GET /api/matches/{id}/votes`.
- Прочее: auth, follow, feed, notifications, communities, moderation, leaderboard, leagues, health, PWA.

## 🎨 Фронтенд (`static/`)

- `app.js`: рендер матчей, фильтры top/all/club/live/scheduled/finished, сортировка по tier → статус → время, LIVE без `0'`.
- `league_group.js`: пост-фактум группировка матчей по лигам (заголовки `.league-header.tier-1/2/3/99`, топ-лиги сверху). Перехватывает `window.loadMatches`.
- `match_extras.js`: во вкладке «Статистика» добавляет расширенную статистику и таймлайн событий.
- `style.css`: тёмная тема, стили `.league-header`, `.match-extra-card`, `.stat-row`, `.event-row`.

## 🐞 Известные баги / TODO (для следующего ИИ)

1. **Логотипы клубов:** у Arsenal, Crystal Palace и др. пустой/серый кружок — проверить, приходят ли `home_logo`/`away_logo` от SportScore; если нет — fallback на инициалы/иконку мяча; проверить CSS `teamAvatar` (видимость букв).
2. **Голосование «Лучший игрок»:** сейчас произвольный текст (`PlayerVote.player_name`). Нужен список игроков матча (составы). Проверить, отдаёт ли SportScore lineups.
3. **404 на `/static/chat_enhance.js` и т.п.:** пути в `index.html` с `/static/`, а файлы раздаются как `/chat_enhance.js`. Починить пути.
4. **«Предстоящие» перегружены:** в `scheduled` попадают `tomorrow` и `day_after` (через 1–2 дня). Ограничить «Предстоящие» сегодня+ближайшими (например, `kickoff <= now + 24h`), убрать `day_after` из отображения scheduled.
5. **Фильтрация как на soccer365:** выбор даты (сегодня/завтра), поиск по команде/лиге, фильтр по стране/популярным лигам, вкладка «Расписание» по датам.
6. **Прогноз на серию** (долгосрочные ставки), **лига друзей (UI)**, **карма в UI** (показывать `avatar_frame`/`nickname_color`/`special_reaction`), **опросы/дуэли в UI**.
7. **Блок C (UI/UX):** иконки (Lucide CDN), тёмная тема, мобильная адаптация, полировка чата и профиля.
8. **Синк:** 5–6 запросов раз в 60 сек; следить за `429`; при `429` — интервал 120 сек или меньше запросов.

## 🤝 Handoff (как продолжить)

1. Прочитай этот README и `ROADMAP.md`.
2. Проверь, что сервер запускается: `uvicorn main:app --reload`.
3. Спроси пользователя, какую задачу берём следующей (из TODO выше).
4. Дай готовый блок для терминала, который правит файлы, компилирует, коммитит и пушит.
5. В конце каждого ответа — команда `uvicorn main:app --reload`.