import json
import logging
import os
import random
import time

import requests
from PIL import Image

from config import *
from sqlighter import SQLighter

logging.basicConfig(level=logging.INFO)

REQUEST_TIMEOUT = 30
VK_API_MAX_RETRIES = 3
VK_API_RETRY_DELAY = 2
db = SQLighter("posts.db")


def write_json(data, filename):
    with open(filename, "w", encoding="utf-8") as file:
        json.dump(data, file, indent=2, ensure_ascii=False)


def _is_group_owner_id(value):
    string_value = str(value).strip()
    return string_value.startswith("-") and string_value[1:].isdigit()


def validate_config():
    issues = []

    if not VK_API_USER:
        issues.append("VK_API_USER is empty")

    if not vk_group:
        issues.append("vk_group is empty")
    else:
        invalid_sources = [group for group in vk_group if not _is_group_owner_id(group)]
        if invalid_sources:
            issues.append(f"vk_group contains invalid owner_id values: {invalid_sources}")

    if not _is_group_owner_id(ownerId_wallPost):
        issues.append("ownerId_wallPost must be negative numeric owner_id, e.g. -123456789")

    if issues:
        for issue in issues:
            logging.error("Config error: %s", issue)
        return False
    return True


def vk_api_call(method, params):
    payload = dict(params)
    payload["access_token"] = VK_API_USER
    payload["v"] = VK_API_V
    url = f"https://api.vk.com/method/{method}"

    for attempt in range(1, VK_API_MAX_RETRIES + 1):
        response = None
        try:
            # Use POST so long message payloads do not overflow URL length limits.
            response = requests.post(url=url, data=payload, timeout=REQUEST_TIMEOUT)
            response.raise_for_status()
            data = response.json()
        except ValueError:
            preview = response.text[:200] if "response" in locals() else ""
            logging.error(
                "VK API returned non-JSON for %s (attempt %s/%s): %s",
                method,
                attempt,
                VK_API_MAX_RETRIES,
                preview,
            )
            if attempt < VK_API_MAX_RETRIES:
                time.sleep(VK_API_RETRY_DELAY)
                continue
            return None
        except requests.RequestException as exc:
            logging.error(
                "VK API request failed for %s (attempt %s/%s): %s",
                method,
                attempt,
                VK_API_MAX_RETRIES,
                exc,
            )
            if attempt < VK_API_MAX_RETRIES:
                time.sleep(VK_API_RETRY_DELAY)
                continue
            return None

        if "error" in data:
            error = data["error"]
            code = error.get("error_code")
            message = error.get("error_msg")
            logging.error("VK API %s error %s: %s", method, code, message)

            # transient API limits/load errors
            if code in {6, 9, 10, 29} and attempt < VK_API_MAX_RETRIES:
                time.sleep(VK_API_RETRY_DELAY)
                continue
            return None

        return data.get("response")

    return None


def find_stop_word(text):
    if not text:
        return None
    for stop_word in stop_list:
        if stop_word and stop_word in text:
            return stop_word
    return None


def clean_text(text):
    if not text:
        return None
    cleaned = text
    for black_word in blacklist:
        cleaned = cleaned.replace(black_word, "")
    cleaned = cleaned.strip()
    return cleaned if cleaned else None


def build_attachments(post):
    attachments_message = ""
    vk_photo = ""
    audio_url = ""
    doc_url = ""

    for attachment in post.get("attachments", []):
        attachment_type = attachment.get("type")

        if attachment_type == "photo":
            sizes = attachment.get("photo", {}).get("sizes", [])
            if not sizes:
                continue
            photo_url = sizes[-1].get("url")
            if not photo_url:
                continue
            local_file = download_img(photo_url)
            if not local_file:
                continue
            uploaded = photos_save(local_file)
            if uploaded:
                vk_photo += uploaded
            continue

        if attachment_type == "audio":
            audio = attachment.get("audio", {})
            owner_id = audio.get("owner_id")
            audio_id = audio.get("id")
            if owner_id is not None and audio_id is not None:
                audio_url += f"audio{owner_id}_{audio_id},"
            continue

        if attachment_type == "doc":
            doc = attachment.get("doc", {})
            owner_id = doc.get("owner_id")
            doc_id = doc.get("id")
            if owner_id is not None and doc_id is not None:
                doc_url += f"doc{owner_id}_{doc_id},"
            continue

        logging.info("Skip unsupported attachment type: %s", attachment_type)

    attachments_message += vk_photo + audio_url + doc_url
    return attachments_message.rstrip(",")


def publish_post(text, attachments_message):
    params = {
        "owner_id": ownerId_wallPost,
        "from_group": from_group_wallPost,
    }
    if text:
        params["message"] = text
    if attachments_message:
        params["attachments"] = attachments_message

    return vk_api_call("wall.post", params)


def process_source_post(post):
    if post.get("is_pinned") == 1:
        return

    text = post.get("text")
    post_id = post.get("id")
    owner_id = post.get("owner_id")

    if post_id is None or owner_id is None:
        return

    wall_id = f"{owner_id}_{post_id}"
    if db.post_exists(wall_id):
        return

    stop_word = find_stop_word(text)
    if stop_word:
        db.add_post(post_id, owner_id, text, wall_id, "", stop_word)
        logging.info("Skip source post %s due stop word: %s", wall_id, stop_word)
        return

    cleaned_text = clean_text(text)
    attachments_message = build_attachments(post)

    if not cleaned_text and not attachments_message:
        db.add_post(post_id, owner_id, cleaned_text, wall_id, "", None)
        logging.info("Skip source post %s because result is empty", wall_id)
        return

    result = publish_post(cleaned_text, attachments_message)
    if not result:
        logging.error("Failed to publish source post %s", wall_id)
        return

    db.add_post(post_id, owner_id, cleaned_text, wall_id, attachments_message, None)
    logging.info("Published source post %s -> target post id %s", wall_id, result.get("post_id"))

    if tSleep_post > 0:
        time.sleep(tSleep_post)


def main():
    if not validate_config():
        logging.error("Aborting execution because the configuration is not ready.")
        return

    os.makedirs("temp_img", exist_ok=True)

    while True:
        for group in vk_group:
            logging.info("Reading source group %s", group)
            response = vk_api_call(
                "wall.get",
                {
                    "owner_id": group,
                    "count": count_wallGet,
                    "filter": filter_wallGet,
                    "extended": extended_wallGet,
                },
            )
            if not response:
                continue

            for post in response.get("items", []):
                process_source_post(post)

            if tSleep_for > 0:
                time.sleep(tSleep_for)

        if RUN_ONCE:
            logging.info("RUN_ONCE enabled, stop after first full pass.")
            break

        if tSleep > 0:
            time.sleep(tSleep)


def photos_save(file_name):
    upload_url = get_upload_server()
    if not upload_url:
        return None

    try:
        with open(file_name, "rb") as image_file:
            uploaded = requests.post(
                upload_url,
                files={"file1": image_file},
                timeout=REQUEST_TIMEOUT,
            ).json()
    except (requests.RequestException, OSError, ValueError) as exc:
        logging.error("Failed to upload photo file to VK upload server: %s", exc)
        return None

    response = vk_api_call(
        "photos.saveWallPhoto",
        {
            "group_id": ownerId_wallPost.lstrip("-"),
            "server": uploaded.get("server"),
            "photo": uploaded.get("photo"),
            "hash": uploaded.get("hash"),
        },
    )
    if not response:
        return None

    try:
        os.remove(file_name)
    except OSError:
        pass

    first = response[0]
    owner_id = first.get("owner_id")
    photo_id = first.get("id")
    if owner_id is None or photo_id is None:
        return None
    return f"photo{owner_id}_{photo_id},"


def get_upload_server():
    response = vk_api_call(
        "photos.getWallUploadServer",
        {
            "group_id": ownerId_wallPost.lstrip("-"),
        },
    )
    if not response:
        return None
    return response.get("upload_url")


def download_img(url):
    first_file_name = f"temp_img/{random.randint(1, 999999999999)}.jpg"
    second_file_name = f"temp_img/{random.randint(1, 999999999999)}.jpg"

    try:
        image_bytes = requests.get(url, timeout=REQUEST_TIMEOUT)
        image_bytes.raise_for_status()

        with open(first_file_name, "wb") as out:
            out.write(image_bytes.content)

        with Image.open(first_file_name) as file_edit, Image.open("watermark.png") as watermark:
            width, height = file_edit.size
            width2, height2 = watermark.size

            water_width = width - width2 - 15
            water_height = height - height2 - 15

            alpha_mask = watermark.split()[3].point(lambda alpha: alpha * TRANSPARENCY / 100.0)
            file_edit.paste(watermark, (water_width, water_height), mask=alpha_mask)

            ready = file_edit.convert("RGB")
            ready.save(second_file_name, quality=95)

        os.remove(first_file_name)
        return second_file_name
    except (requests.RequestException, OSError, ValueError) as exc:
        logging.error("Failed to process image %s: %s", url, exc)
        try:
            if os.path.exists(first_file_name):
                os.remove(first_file_name)
        except OSError:
            pass
        try:
            if os.path.exists(second_file_name):
                os.remove(second_file_name)
        except OSError:
            pass
        return None


if __name__ == "__main__":
    main()
