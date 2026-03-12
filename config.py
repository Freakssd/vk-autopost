import os


def _load_dotenv(path):
    if not os.path.exists(path):
        return
    with open(path, "r", encoding="utf-8") as env_file:
        for line in env_file:
            stripped = line.strip()
            if not stripped or stripped.startswith("#") or "=" not in stripped:
                continue
            key, value = stripped.split("=", 1)
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            if key and key not in os.environ:
                os.environ[key] = value


_load_dotenv(".env")


def _parse_group_list(env_key, default):
    raw = os.environ.get(env_key, "").strip()
    if raw:
        cleaned = [item.strip() for item in raw.split(",") if item.strip()]
        if cleaned:
            return cleaned
    return default


def _parse_words_list(env_key, default):
    raw = os.environ.get(env_key, "").strip()
    if not raw:
        return default
    return [item.strip() for item in raw.split(",") if item.strip()]


def _normalize_token(raw):
    token = (raw or "").strip()
    if "access_token=" in token:
        token = token.split("access_token=", 1)[1]
    if "&" in token:
        token = token.split("&", 1)[0]
    if token.startswith("#"):
        token = token[1:]
    return token


def _parse_int(env_key, default):
    raw = os.environ.get(env_key, "").strip()
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


# Можно указывать либо сам токен, либо строку вида "#access_token=...&expires_in=..."
VK_API_USER = _normalize_token(
    os.environ.get(
        "VK_API_ACCESS_TOKEN",
        "",
    )
)
VK_API_V = "5.131"

# Source group IDs (owner_id values, negative for communities). You can override with the
# `VK_SOURCE_GROUP_IDS` env var by separating IDs with commas.
vk_group = _parse_group_list("VK_SOURCE_GROUP_IDS", ["-123456789"])

filter_wallGet = "all"
count_wallGet = _parse_int("VK_WALL_GET_COUNT", 5)  # максимум 100
extended_wallGet = 0

# Целевая группа, в которую будут публиковаться посты. Замените на собственный owner_id или
# выставьте `VK_TARGET_GROUP_ID`.
ownerId_wallPost = os.environ.get("VK_TARGET_GROUP_ID", "-987654321")
from_group_wallPost = 1

blacklist = _parse_words_list("VK_BLACKLIST", [])
stop_list = _parse_words_list("VK_STOP_LIST", [])

TRANSPARENCY = 15  # Процент непрозрачности водяного знака на фото.

# Тайминги (в секундах)
tSleep = _parse_int("VK_SLEEP", 5)
tSleep_for = _parse_int("VK_SLEEP_FOR", 5)
tSleep_post = _parse_int("VK_SLEEP_POST", 1728)

# Для отладки можно запустить один проход: VK_RUN_ONCE=1
RUN_ONCE = os.environ.get("VK_RUN_ONCE", "0").strip() == "1"
