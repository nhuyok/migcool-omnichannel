
import os
import logging

import requests


logger = logging.getLogger(__name__)


class OutboundMessageError(Exception):
    """Lỗi gửi tin nhắn ra nền tảng bên ngoài."""
class OutboundMessageUncertain(OutboundMessageError):
    """Không xác định được nền tảng đã nhận tin nhắn hay chưa."""

def _post_json(url, payload, token, token_in_header=False):
    headers = {"Content-Type": "application/json"}
    params = {}

    if token_in_header:
        headers["Authorization"] = f"Bearer {token}"
    else:
        params["access_token"] = token

    try:
        response = requests.post(
            url,
            json=payload,
            headers=headers,
            params=params,
            timeout=20,
        )
    except requests.Timeout:
        raise OutboundMessageError(
            "Yêu cầu gửi tin nhắn bị timeout. "
            "Chưa xác định được nền tảng đã nhận tin hay chưa; "
            "không nên gửi lại ngay."
        ) from None
    except requests.RequestException:
        logger.exception("Outbound network request failed.")
        raise OutboundMessageError(
            "Không thể kết nối đến API nền tảng."
        ) from None

    try:
        data = response.json()
    except ValueError:
        data = {}

    if not isinstance(data, dict):
        data = {}

    if not response.ok:
        error = data.get("error", {})
        if isinstance(error, dict):
            detail = error.get(
                "message",
                "Nền tảng từ chối yêu cầu."
            )
        else:
            detail = "Nền tảng từ chối yêu cầu."

        raise OutboundMessageError(
            f"API trả về HTTP {response.status_code}: {detail}"
        )

    return data


def send_facebook_message(conversation, content):
    identity = conversation.channel_identity

    # 1. Kiểm tra nền tảng
    if conversation.platform != "facebook":
        raise OutboundMessageError(
            "Hội thoại không thuộc Facebook."
        )

    # 2. Kiểm tra danh tính khách hàng
    if identity is None:
        raise OutboundMessageError(
            "Hội thoại chưa có danh tính Facebook."
        )

    if identity.platform != "facebook":
        raise OutboundMessageError(
            "Danh tính khách hàng không thuộc Facebook."
        )

    # 3. Kiểm tra Page ID
    page_id = conversation.external_account_id

    if not page_id:
        raise OutboundMessageError(
            "Thiếu Page ID của Facebook."
        )

    if identity.external_account_id != page_id:
        raise OutboundMessageError(
            "Page ID của hội thoại không khớp "
            "với danh tính khách hàng."
        )

    # 4. Kiểm tra PSID
    recipient_id = identity.external_customer_id

    if not recipient_id:
        raise OutboundMessageError(
            "Thiếu ID người nhận Facebook."
        )

    # 5. Kiểm tra nội dung
    if not isinstance(content, str) or not content.strip():
        raise OutboundMessageError(
            "Nội dung tin nhắn không hợp lệ."
        )

    # 6. Lấy cấu hình
    token = os.getenv("FACEBOOK_PAGE_ACCESS_TOKEN")
    version = os.getenv("META_GRAPH_API_VERSION")

    if not token or not version:
        raise OutboundMessageError(
            "Chưa cấu hình FACEBOOK_PAGE_ACCESS_TOKEN "
            "hoặc META_GRAPH_API_VERSION."
        )

    version = version.strip().strip("/")

    if not version.startswith("v"):
        version = f"v{version}"

    url = (
        f"https://graph.facebook.com/"
        f"{version}/{page_id}/messages"
    )

    # 7. Gửi tin nhắn
    result = _post_json(
        url,
        {
            "recipient": {
                "id": recipient_id
            },
            "messaging_type": "RESPONSE",
            "message": {
                "text": content.strip()
            },
        },
        token,
        token_in_header=True,
    )

    # 8. Kiểm tra kết quả
    message_id = result.get("message_id")

    if not message_id:
        raise OutboundMessageError(
            "Facebook không trả về message_id."
        )

    return str(message_id)


def send_instagram_message(conversation, content):
    identity = conversation.channel_identity

    if identity is None or not identity.external_customer_id:
        raise OutboundMessageError(
            "Thiếu ID người nhận Instagram."
        )

    if conversation.platform != "instagram":
        raise OutboundMessageError(
            "Hội thoại không thuộc Instagram."
        )

    if identity.platform != "instagram":
        raise OutboundMessageError(
            "Danh tính khách hàng không thuộc Instagram."
        )

    if not isinstance(content, str) or not content.strip():
        raise OutboundMessageError("Nội dung tin nhắn không hợp lệ.")

    account_id = conversation.external_account_id
    token = os.getenv("INSTAGRAM_ACCESS_TOKEN", "").strip()
    version = os.getenv("META_GRAPH_API_VERSION", "v26.0").strip().strip("/")
    if not version.startswith("v"):
        version = f"v{version}"

    api_base = os.getenv("INSTAGRAM_API_BASE_URL", "").strip().rstrip("/")
    if not api_base:
        api_base = (
            "https://graph.facebook.com"
            if token.startswith("EAA")
            else "https://graph.instagram.com"
        )

    if not account_id or not token:
        raise OutboundMessageError(
            "Chưa cấu hình đầy đủ INSTAGRAM_ACCESS_TOKEN trong .env."
        )

    # Với Instagram Login Token (IG...), dùng /me/messages hoặc /{account_id}/messages kèm Bearer token
    target_path = "me" if api_base.endswith("graph.instagram.com") else account_id
    url = f"{api_base}/{version}/{target_path}/messages"

    result = _post_json(
        url,
        {
            "recipient": {
                "id": identity.external_customer_id
            },
            "message": {
                "text": content.strip()
            },
        },
        token,
        token_in_header=True,
    )

    message_id = result.get("message_id")

    if not message_id:
        raise OutboundMessageError(
            "API Instagram không trả về message_id."
        )

    return str(message_id)


def send_telegram_message(conversation, content):
    bot_token = os.getenv("TELEGRAM_BOT_TOKEN")
    if not bot_token:
        try:
            from django.conf import settings
            env_file = settings.BASE_DIR / ".env"
            if env_file.exists():
                for line in env_file.read_text(encoding="utf-8").splitlines():
                    if line.startswith("TELEGRAM_BOT_TOKEN="):
                        bot_token = line.split("=", 1)[1].strip().strip("\"'")
                        break
        except Exception:
            pass

    if not bot_token:
        raise OutboundMessageError(
            "Chưa cấu hình TELEGRAM_BOT_TOKEN trong .env."
        )

    chat_id = conversation.external_conversation_id

    if not chat_id:
        raise OutboundMessageError(
            "Thiếu Telegram chat_id."
        )

    url = (
        f"https://api.telegram.org/"
        f"bot{bot_token}/sendMessage"
    )

    try:
        response = requests.post(
            url,
            json={
                "chat_id": chat_id,
                "text": content,
            },
            timeout=20,
        )
    except requests.Timeout:
        raise OutboundMessageError(
            "Telegram request bị timeout; "
            "chưa xác định được kết quả gửi."
        ) from None
    except requests.RequestException:
        logger.exception("Telegram network request failed.")
        raise OutboundMessageError(
            "Không thể kết nối đến Telegram Bot API."
        ) from None

    try:
        data = response.json()
    except ValueError:
        data = {}

    if (
        not response.ok
        or not isinstance(data, dict)
        or not data.get("ok")
    ):
        description = (
            data.get("description", "Telegram từ chối yêu cầu.")
            if isinstance(data, dict)
            else "Telegram từ chối yêu cầu."
        )
        raise OutboundMessageError(
            f"Telegram API trả về HTTP {response.status_code}: "
            f"{description}"
        )

    message_id = data.get("result", {}).get("message_id")

    if message_id is None:
        raise OutboundMessageError(
            "Telegram không trả về message_id."
        )

    return str(message_id)


def send_shopee_message(conversation, content):
    from tickets.services.pancake import get_pancake_shopee_config, send_pancake_message

    if conversation.platform != "shopee":
        raise OutboundMessageError("Hội thoại không thuộc Shopee.")

    if not isinstance(content, str) or not content.strip():
        raise OutboundMessageError("Nội dung tin nhắn không hợp lệ.")

    pk_page_id, pk_token = get_pancake_shopee_config()
    if not pk_token:
        raise OutboundMessageError(
            "Chưa cấu hình PANCAKE_SHOPEE_ACCESS_TOKEN trong .env."
        )

    ext_acc = str(conversation.external_account_id or "").strip()
    try:
        return send_pancake_message(
            page_id=ext_acc or pk_page_id,
            conversation_id=conversation.external_conversation_id,
            content=content,
            access_token=pk_token,
        )
    except requests.Timeout:
        raise OutboundMessageError(
            "Pancake/Shopee request bị timeout; chưa xác định được kết quả gửi."
        ) from None
    except Exception as exc:
        raise OutboundMessageError(
            f"Không thể gửi tin nhắn Shopee qua Pancake: {exc}"
        ) from None


def send_outbound_message(conversation, content):
    platform = conversation.platform

    if platform == "facebook":
        return send_facebook_message(conversation, content)

    if platform == "instagram":
        return send_instagram_message(conversation, content)

    if platform == "telegram":
        return send_telegram_message(conversation, content)

    if platform == "shopee":
        return send_shopee_message(conversation, content)

    raise OutboundMessageError(
        f"Chưa hỗ trợ gửi tin nhắn qua nền tảng: {platform}."
    )
