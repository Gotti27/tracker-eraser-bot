import logging
import os
import re
from io import BytesIO
from urllib.parse import urlparse

import requests
import telebot
from dotenv import load_dotenv
from telebot.types import Message, ReplyParameters

load_dotenv()
TOKEN = os.getenv('BOT_TOKEN')
trackers = {tracker for tracker in os.getenv('TRACKERS', '').split(',') if tracker}
logger = logging.getLogger(__name__)

bot = telebot.TeleBot(TOKEN)

REEL_URL_PATTERN = re.compile(
    r'^(?:https?://)?(?:www\.)?instagram\.com/(?:reel|reels)/([A-Za-z0-9_-]+)'
)
SAVERAPI_URL = 'https://saverapi.net/api/all-in-one-downloader-api'


@bot.message_handler(commands=['start'])
def send_welcome(message):
    bot.reply_to(message, "Hi, time to get rid of some tracking params")


def extract_reel_shortcode(url):
    match = REEL_URL_PATTERN.match(url)
    return match.group(1) if match else None


def is_valid_instagram_reel_url(url):
    return extract_reel_shortcode(url) is not None


def get_reel_blob(url):
    if extract_reel_shortcode(url) is None:
        return None

    api_key = os.getenv('SAVERAPI_KEY')
    if not api_key:
        raise RuntimeError('SAVERAPI_KEY must be set')

    response = requests.get(
        SAVERAPI_URL,
        params={'url': url},
        headers={'x-api-key': api_key},
        timeout=(10, 60),
    )
    response.raise_for_status()
    data = response.json()
    download_url = data.get('download_url')
    if data.get('error') or not download_url:
        raise RuntimeError(f"SaverAPI error: {data.get('message') or data}")

    video = requests.get(download_url, timeout=(10, 60))
    video.raise_for_status()

    return BytesIO(video.content)


def clean_url(url):
    parsed_url = urlparse(url)
    if parsed_url.query == '':
        return url

    cleaned = ""
    for query in parsed_url.query.split('&'):
        q = query.split('=')
        key = q[0]
        val = q[1]
        if key in trackers:
            continue

        cleaned += key + '=' + val + '&'

    cleaned = cleaned[:-1]
    parsed_url = parsed_url._replace(query=cleaned)
    return parsed_url.geturl()


def handle_message(message):
    reply = "Cleaned urls:\n"
    detected = False
    download_failed = False
    video = None
    if not message.entities:
        return

    for entity in message.entities:
        if entity.type != 'url':
            continue

        url = message.text[entity.offset:entity.offset + entity.length]
        cleaned = clean_url(url)

        if is_valid_instagram_reel_url(cleaned):
            try:
                blob = get_reel_blob(cleaned)
                if blob is not None:
                    video = telebot.types.InputFile(blob)
            except Exception:
                logger.exception("Failed to download reel: %s", cleaned)
                download_failed = True

        if cleaned != url:
            detected = True
            reply += cleaned + '\n'

    if video is not None:
        bot.send_video(message.chat.id, video=video, reply_parameters=ReplyParameters(message.message_id),
                       caption=reply if detected else None)
        logger.info("Sent reel video to chat %s", message.chat.id)
    elif detected:
        bot.reply_to(message, reply)
    elif download_failed:
        bot.reply_to(message, "An error occurred, try again")


@bot.message_handler(func=lambda msg: True)
def handle_message_entrypoint(message: Message):
    try:
        handle_message(message)
    except Exception:
        logger.exception("Failed to handle message")
        bot.reply_to(message, "An error occurred, try again")


if __name__ == '__main__':
    logging.basicConfig(level=logging.INFO)
    print("Bot started")
    bot.infinity_polling()
