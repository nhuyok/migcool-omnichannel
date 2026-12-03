import logging
import os

import requests

from tickets.models import ChannelIdentity
from tickets.services.inbound import process_inbound_message

logger = logging.getLogger(__name__)


def _get_instagram_api_config():
    token = os.getenv("INSTAGRAM_ACCESS_TOKEN", "").strip()
    version = os.getenv("META_GRAPH_API_VERSION", "v26.0").strip().strip("/")
    if not version.startswith("v"):
        version = f"v{version}"

    api_base = os.getenv("INSTAGRAM_API_BASE_URL", "").strip().rstrip("/")
    if not api_base:
        # Token bắt đầu bằng EAA là Facebook Page Token -> dùng graph.facebook.com
        # Token bắt đầu bằng IG là Instagram Login Token -> dùng graph.instagram.com
        api_base = (
            "https://graph.facebook.com"
            if token.startswith("EAA")
            else "https://graph.instagram.com"
        )
    return token, version, api_base


def fetch_instagram_user_name(igsid):
    """Lấy tên hoặc @username thật của khách hàng Instagram qua Graph API."""
    token, version, api_base = _get_instagram_api_config()
    if not token or not igsid:
        return ""

    try:
        resp = requests.get(
            f"{api_base}/{version}/{igsid}",
            params={"fields": "name,username"},
            headers={"Authorization": f"Bearer {token}"},
            timeout=3,
        )
        if resp.ok:
            data = resp.json()
            if isinstance(data, dict):
                name = (data.get("name") or "").strip()
                username = (data.get("username") or "").strip()
                if name and username:
                    return f"{name} (@{username})"
                if name:
                    return name
                if username:
                    return f"@{username}"
        else:
            logger.info("IG profile lookup HTTP %s: %s", resp.status_code, resp.text[:200])
    except Exception as exc:
        logger.debug(f"Could not fetch Instagram profile for {igsid}: {exc}")

    return ""


def _parse_instagram_message_content(msg):
    """Chuẩn hóa văn bản, hình ảnh, nhãn dán, video, story mention, reel từ Instagram DM."""
    text = (msg.get("text") or "").strip()
    attachments = msg.get("attachments") or []
    parts = []
    msg_type = "text"

    for att in attachments:
        if not isinstance(att, dict):
            continue
        att_type = (att.get("type") or "").lower()
        payload = att.get("payload") or {}
        url = (payload.get("url") or "").strip()

        if att_type == "image":
            msg_type = "image"
            parts.append(f"[Hình ảnh: {url}]" if url else "[Hình ảnh]")
        elif att_type in ("sticker", "ig_reel", "share"):
            if att_type == "sticker":
                msg_type = "sticker"
                parts.append(f"[Nhãn dán: {url}]" if url else "[Nhãn dán]")
            elif att_type == "ig_reel":
                msg_type = "video"
                parts.append("[Instagram Reel]")
            else:
                msg_type = "share"
                parts.append("[Bài viết chia sẻ]")
        elif att_type == "video":
            msg_type = "video"
            parts.append("[Video clip]")
        elif att_type == "audio":
            msg_type = "audio"
            parts.append("[Tin nhắn thoại]")
        elif att_type == "story_mention":
            msg_type = "story_mention"
            parts.append("[Đã nhắc đến bạn trong Story]")
        else:
            msg_type = att_type or "other"
            parts.append("[Tin nhắn đa phương tiện]")

    if text:
        parts.append(text)

    content = " ".join(p for p in parts if p).strip()
    return content or "[Tin nhắn đa phương tiện]", msg_type


def extract_instagram_events(payload):
    """
    Trích xuất tin nhắn khách gửi từ Webhook JSON của Instagram (object == 'instagram').
    Tự động bỏ qua tin echo (is_echo), tin do chính tài khoản IG gửi, và read/reaction events.
    """
    if not isinstance(payload, dict):
        return []

    if payload.get("object") not in (None, "instagram"):
        return []

    events = []
    for entry in payload.get("entry") or []:
        if not isinstance(entry, dict):
            continue
        entry_ig_id = str(entry.get("id") or "").strip()

        for messaging in entry.get("messaging") or []:
            if not isinstance(messaging, dict):
                continue

            sender = messaging.get("sender") or {}
            recipient = messaging.get("recipient") or {}
            sender_id = str(sender.get("id") or "").strip()
            recipient_id = str(recipient.get("id") or "").strip()
            account_id = entry_ig_id or recipient_id

            if not sender_id or not account_id:
                continue

            # Bỏ qua tin do chính tài khoản Instagram shop gửi ra
            if sender_id == account_id:
                continue

            msg = messaging.get("message")
            if isinstance(msg, dict):
                if msg.get("is_echo") or msg.get("is_deleted"):
                    continue

                mid = str(msg.get("mid") or "").strip()
                if not mid:
                    ts = messaging.get("timestamp") or ""
                    mid = f"ig_mid_{sender_id}_{ts}"

                content, msg_type = _parse_instagram_message_content(msg)
                events.append({
                    "account_id": account_id,
                    "sender_id": sender_id,
                    "message_id": mid,
                    "content": content,
                    "message_type": msg_type,
                })
                continue

            postback = messaging.get("postback")
            if isinstance(postback, dict):
                title = (postback.get("title") or postback.get("payload") or "").strip()
                if title:
                    mid = str(postback.get("mid") or "").strip()
                    if not mid:
                        ts = messaging.get("timestamp") or ""
                        mid = f"ig_pb_{sender_id}_{ts}"
                    events.append({
                        "account_id": account_id,
                        "sender_id": sender_id,
                        "message_id": mid,
                        "content": title,
                        "message_type": "text",
                    })

    return events


def handle_instagram_webhook_payload(payload):
    """Đồng bộ tin nhắn từ Instagram Webhook vào Migcool + chạy Gemini AI nền."""
    events = extract_instagram_events(payload)
    processed = []

    for ev in events:
        account_id = ev["account_id"]
        sender_id = ev["sender_id"]
        ext_convo_id = f"ig_{account_id}_{sender_id}"

        existing_identity = ChannelIdentity.objects.filter(
            platform="instagram",
            external_account_id=account_id,
            external_customer_id=sender_id,
        ).first()

        if existing_identity and existing_identity.display_name and not existing_identity.display_name.startswith("Instagram User "):
            display_name = existing_identity.display_name
        else:
            fetched = fetch_instagram_user_name(sender_id)
            display_name = fetched or f"Instagram User {sender_id}"

        result = process_inbound_message(
            platform="instagram",
            external_account_id=account_id,
            external_conversation_id=ext_convo_id,
            external_customer_id=sender_id,
            external_message_id=ev["message_id"],
            content=ev["content"],
            display_name=display_name,
            message_type=ev["message_type"],
        )
        processed.append(result)

    return processed
