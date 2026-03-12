# VK Autopost

Python-скрипт для автопоста из одной/нескольких групп VK в целевую группу VK.

Что делает:
- читает последние посты из `VK_SOURCE_GROUP_IDS`;
- фильтрует текст по `VK_STOP_LIST` и `VK_BLACKLIST`;
- при наличии фото накладывает `watermark.png`;
- публикует в `VK_TARGET_GROUP_ID`;
- сохраняет обработанные `wall_id` в SQLite (`posts.db`), чтобы не постить дубли.

## Требования
- Python 3.9+
- Linux/macOS
- валидный VK API token с правами на чтение стены источника и публикацию в целевую группу

## Быстрый старт (локально)
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Заполни `.env`:
- `VK_API_ACCESS_TOKEN`
- `VK_SOURCE_GROUP_IDS`
- `VK_TARGET_GROUP_ID`

Проверка одним проходом:
```bash
VK_RUN_ONCE=1 VK_SLEEP_POST=0 python post.py
```

Постоянный режим:
```bash
python post.py
```

## Конфигурация (.env)
- `VK_API_ACCESS_TOKEN` - токен VK API (можно и полный фрагмент `#access_token=...&expires_in=...`)
- `VK_SOURCE_GROUP_IDS` - список source-групп через запятую (пример: `-123,-456`)
- `VK_TARGET_GROUP_ID` - целевая группа (пример: `-789`)
- `VK_WALL_GET_COUNT` - сколько постов читать за проход (по умолчанию 5)
- `VK_SLEEP` - пауза между полными циклами
- `VK_SLEEP_FOR` - пауза между группами
- `VK_SLEEP_POST` - пауза после успешной публикации
- `VK_STOP_LIST` - стоп-слова через запятую
- `VK_BLACKLIST` - слова для удаления из текста через запятую
- `VK_RUN_ONCE` - `1` для одного прохода и выхода

## Деплой на сервер (systemd)
```bash
cd /opt/vk-autopost
./setup_server.sh
cp .env.example .env
nano .env
```

Проверка:
```bash
source .venv/bin/activate
VK_RUN_ONCE=1 VK_SLEEP_POST=0 python post.py
```

Юнит:
`/etc/systemd/system/vk-autopost.service`

```ini
[Unit]
Description=VK Autopost Bot
After=network-online.target
Wants=network-online.target
StartLimitIntervalSec=0

[Service]
Type=simple
User=autopost
Group=autopost
WorkingDirectory=/opt/vk-autopost
ExecStart=/opt/vk-autopost/run.sh
Restart=always
RestartSec=5
Environment=PYTHONUNBUFFERED=1

[Install]
WantedBy=multi-user.target
```

Применение:
```bash
sudo useradd -r -s /usr/sbin/nologin -d /opt/vk-autopost autopost || true
sudo chown -R autopost:autopost /opt/vk-autopost
sudo systemctl daemon-reload
sudo systemctl enable --now vk-autopost
sudo systemctl status vk-autopost --no-pager
```

Логи:
```bash
sudo journalctl -u vk-autopost -f
```

## Перед публикацией в GitHub
- проверь, что `.env` не содержит реальный токен;
- не коммить `posts.db`;
- не коммить `.venv`, `.idea`, `.codex`, `__pycache__` (все уже в `.gitignore`);
- если токен уже где-то засветился, выпусти новый в VK.
