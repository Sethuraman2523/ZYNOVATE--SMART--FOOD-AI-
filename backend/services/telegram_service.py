import os
import json
import urllib.request
import urllib.parse


def send_telegram_message(message, chat_id=None):

    bot_token = os.getenv("TELEGRAM_BOT_TOKEN")
    chat_id = chat_id or os.getenv("TELEGRAM_CHAT_ID")

    if not bot_token or not chat_id:

        print("Telegram not configured. Demo notification:")
        print(message)

        return {
            "status": "SIMULATED",
            "message": message
        }

    url = f"https://api.telegram.org/bot{bot_token}/sendMessage"

    data = urllib.parse.urlencode({
        "chat_id": chat_id,
        "text": message
    }).encode()

    try:

        with urllib.request.urlopen(
            url,
            data=data,
            timeout=10
        ) as response:

            result = json.loads(response.read())

            return {
                "status": "SENT" if result.get("ok") else "FAILED"
            }

    except Exception:

        return {
            "status": "FAILED",
            "message": "Telegram delivery failed"
        }


if __name__ == "__main__":

    result = send_telegram_message(
        "FreshPulse AI - Test notification"
    )

    print(result["status"])