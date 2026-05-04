# SellerSpy WB

Telegram-бот для продавцов **Wildberries**: отслеживает цены, остатки и рейтинг
конкурентов по артикулу или магазину и отправляет уведомления при заметных
изменениях.

## Возможности

- `/track <артикул>` — добавить товар в отслеживание (лимит 3 для бесплатного плана)
- `/untrack <артикул>` — убрать товар
- `/list` — список отслеживаемых товаров с актуальными ценами/остатками
- `/report <артикул>` — полный отчёт (цены, остатки по складам, рейтинг, динамика за 7 дней)
- `/chart <артикул>` *(Premium)* — PNG-график цены за 30 дней
- `/seller <ID>` *(Premium)* — анализ магазина: средний рейтинг/цена, топ товаров
- `/subscribe`, `/status` — Premium-подписка через Telegram Stars
- `/admin` — статистика для администратора
- Уведомления при изменении цены ≥5 %, падении остатков ≥50 %, росте рейтинга/отзывов

## Технический стек

- Python 3.11+
- [aiogram 3.x](https://docs.aiogram.dev/) — Telegram Bot API
- [aiohttp](https://docs.aiohttp.org/) — асинхронные запросы к WB
- [aiosqlite](https://aiosqlite.omnilib.dev/) — SQLite-хранилище
- [APScheduler](https://apscheduler.readthedocs.io/) — фоновые проверки
- [matplotlib](https://matplotlib.org/) — графики
- [python-dotenv](https://pypi.org/project/python-dotenv/) — конфигурация

## Структура

```
sellerspy_bot/
├── bot.py                 # точка входа
├── config.py              # настройки из .env
├── database/
│   ├── db.py              # подключение к SQLite + репозитории
│   └── models.py          # DDL и dataclasses
├── parsers/
│   ├── wb_product.py      # парсер товара по артикулу
│   ├── wb_seller.py       # парсер магазина
│   └── wb_search.py       # парсер поисковой выдачи
├── handlers/
│   ├── start.py           # /start, /help
│   ├── track.py           # /track, /untrack, /list + callbacks
│   ├── report.py          # /report, /chart, /seller + callbacks
│   ├── subscription.py    # /subscribe, /status, Telegram Stars
│   └── admin.py           # /admin
├── keyboards/
│   └── inline.py          # inline-клавиатуры и callback-схема
├── scheduler/
│   └── checker.py         # APScheduler-джоб с уведомлениями
├── utils/
│   ├── charts.py          # PNG-график цен
│   └── format.py          # форматирование сообщений
└── requirements.txt
```

## Запуск

```bash
# 1. Зависимости
python -m pip install -r requirements.txt

# 2. Настройки
cp .env.example .env
# заполните BOT_TOKEN и ADMIN_ID

# 3. Инициализация БД (опционально, иначе создаётся при первом запуске)
python bot.py init-db

# 4. Запуск
python bot.py
```

Файл базы по умолчанию — `database/bot.db`.

## Переменные окружения

| Переменная                  | Назначение                                                  | Дефолт                |
| --------------------------- | ----------------------------------------------------------- | --------------------- |
| `BOT_TOKEN`                 | токен от @BotFather                                         | (обязательно)         |
| `ADMIN_ID`                  | Telegram ID администратора                                  | 0 (нет админа)        |
| `DB_PATH`                   | путь к SQLite                                               | `database/bot.db`     |
| `FREE_TRACK_LIMIT`          | лимит товаров для бесплатного плана                         | `3`                   |
| `FREE_CHECK_INTERVAL_HOURS` | интервал проверок для бесплатного плана                     | `12`                  |
| `PREMIUM_TRACK_LIMIT`       | лимит товаров для Premium                                   | `50`                  |
| `PREMIUM_PRICE_STARS`       | стоимость Premium в Telegram Stars                          | `500`                 |
| `PREMIUM_DURATION_DAYS`     | длительность Premium                                        | `30`                  |
| `CHECK_INTERVAL_HOURS`      | интервал основных проверок (Premium)                        | `4`                   |
| `PRICE_CHANGE_PERCENT`      | порог уведомления по изменению цены, %                      | `5`                   |
| `STOCK_DROP_PERCENT`        | порог уведомления по падению остатков, %                    | `50`                  |
| `LOG_LEVEL`                 | уровень логирования                                         | `INFO`                |

## Тесты

```bash
python -m pip install pytest
python -m pytest
```

## Лицензия

Внутренний проект, лицензия не определена.
