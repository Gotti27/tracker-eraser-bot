# tracker-eraser-bot
Simple telegram bot to get rid of tracking query params when sharing urls in group chats

## Configuration

Set in `.env` (loaded via `python-dotenv`) or the environment:

- `BOT_TOKEN`: Telegram bot token
- `TRACKERS`: comma-separated list of query parameters to remove
- `SAVERAPI_KEY`: API key for [SaverAPI](https://saverapi.net/instagram-reels-downloader-api), used to resolve Instagram reels without an Instagram account

Docker:

```
docker run --env-file .env tracker-eraser-bot
```
