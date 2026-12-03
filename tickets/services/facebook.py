import logging
import os

import requests

from tickets.models import ChannelIdentity
from tickets.services.inbound import process_inbound_message

logger = logging.getLogger(__name__)


def fetch_facebook_user_name(psid, page_id=""):
    """
    Lấy tên hiển thị thật của khách hàng Facebook từ Graph API (timeout ngắn 3s).
    Thử theo 3 cách (ưu tiên Conversations API vì ít bị Meta giới hạn quyền hơn User Profile API):
      1. /{page_id}/conversations?platform=messenger&user_id={psid}&fields=participants
      2. /{psid}?fields=name
      3. /{psid}?fields=first_name,last_name
    """
    token = os.getenv("FACEBOOK_PAGE_ACCESS_TOKEN", "").strip()
    version = os.getenv("META_GRAPH_API_VERSION", "v26.0").strip().strip("/")
    if not version.startswith("v"):
        version = f"v{version}"

    if not token or not psid:
        return ""

    # Cách 1: Lấy từ participants của hội thoại (hoạt động tốt với quyền pages_messaging)
    if page_id:
        try:
            resp = requests.get(
                f"https://graph.facebook.com/{version}/{page_id}/conversations",
                params={
                    "platform": "messenger",
                    "user_id": psid,
                    "fields": "participants",
                    "access_token": token,
                },
                timeout=3,
            )
            if resp.ok:
                data = resp.json()
                for conv in data.get("data") or []:
                    participants = (conv.get("participants") or {}).get("data") or []
                    for p in participants:
                        pid = str(p.get("id") or "").strip()
                        pname = (p.get("name") or "").strip()
                        if pname and (pid == str(psid) or pid != str(page_id)):
                            return pname
            else:
                logger.info(
                    "FB conversations name lookup HTTP %s: %s",
                    resp.status_code,
                    resp.text[:200],
                )
        except Exception as exc:
            logger.debug(f"FB conversations name lookup failed for PSID {psid}: {exc}")

    # Cách 2 & 3: Lấy trực tiếp từ User Profile API
    for fields in ("name", "first_name,last_name"):
        try:
            resp = requests.get(
                f"https://graph.facebook.com/{version}/{psid}",
                params={
                    "fields": fields,
                    "access_token": token,
                },
                timeout=3,
            )
            if resp.ok:
                data = resp.json()
                if isinstance(data, dict):
                    full_name = (data.get("name") or "").strip()
                    if not full_name:
                        full_name = f"{data.get('first_name', '')} {data.get('last_name', '')}".strip()
                    if full_name:
                        return full_name
            else:
                logger.info(
                    "FB profile lookup (%s) HTTP %s: %s",
                    fields,
                    resp.status_code,
                    resp.text[:200],
                )
        except Exception as exc:
            logger.debug(f"Could not fetch Facebook profile ({fields}) for PSID {psid}: {exc}")

    return ""


def _parse_message_content(msg):
    """
    Chuyển đổi nội dung tin nhắn Facebook (văn bản, hình ảnh, nhãn dán, video, file...)
    về định dạng hiển thị thống nhất trên Migcool Frontend.
    """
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
        is_sticker = bool(payload.get("sticker_id"))

        if att_type == "image":
            msg_type = "sticker" if is_sticker else "image"
            if url:
                tag = "Nhãn dán" if is_sticker else "Hình ảnh"
                parts.append(f"[{tag}: {url}]")
            else:
                parts.append("[Nhãn dán]" if is_sticker else "[Hình ảnh]")
        elif att_type == "video":
            msg_type = "video"
            parts.append("[Video clip]")
        elif att_type == "audio":
            msg_type = "audio"
            parts.append("[Tin nhắn thoại]")
        elif att_type == "file":
            msg_type = "file"
            parts.append("[Tệp đính kèm]")
        elif att_type == "location":
            msg_type = "location"
            parts.append("[Vị trí]")
        else:
            msg_type = att_type or "other"
            parts.append("[Tin nhắn đa phương tiện]")

    if text:
        parts.append(text)

    content = " ".join(p for p in parts if p).strip()
    return content or "[Tin nhắn đa phương tiện]", msg_type


def extract_facebook_events(payload):
    """
    Trích xuất danh sách tin nhắn hợp lệ từ webhook JSON của Meta Messenger.
    Tự động bỏ qua tin echo (do Page tự gửi), delivery receipts, read receipts.
    """
    if not isinstance(payload, dict):
        return []

    if payload.get("object") not in (None, "page"):
        return []

    events = []
    for entry in payload.get("entry") or []:
        if not isinstance(entry, dict):
            continue
        entry_page_id = str(entry.get("id") or "").strip()

        for messaging in entry.get("messaging") or []:
            if not isinstance(messaging, dict):
                continue

            sender = messaging.get("sender") or {}
            recipient = messaging.get("recipient") or {}
            sender_id = str(sender.get("id") or "").strip()
            recipient_id = str(recipient.get("id") or "").strip()
            page_id = entry_page_id or recipient_id

            if not sender_id or not page_id:
                continue

            # Bỏ qua tin do chính Fanpage gửi ra
            if sender_id == page_id:
                continue

            # Trường hợp 1: Tin nhắn văn bản / đa phương tiện / nhãn dán
            msg = messaging.get("message")
            if isinstance(msg, dict):
                if msg.get("is_echo"):
                    continue

                mid = str(msg.get("mid") or "").strip()
                content, msg_type = _parse_message_content(msg)
                if not mid:
                    ts = messaging.get("timestamp") or ""
                    mid = f"fb_mid_{sender_id}_{ts}"

                events.append({
                    "page_id": page_id,
                    "sender_id": sender_id,
                    "message_id": mid,
                    "content": content,
                    "message_type": msg_type,
                })
                continue

            # Trường hợp 2: Khách bấm nút Postback (VD: Bắt đầu / Xem mẫu)
            postback = messaging.get("postback")
            if isinstance(postback, dict):
                title = (postback.get("title") or postback.get("payload") or "").strip()
                if title:
                    mid = str(postback.get("mid") or "").strip()
                    if not mid:
                        ts = messaging.get("timestamp") or ""
                        mid = f"fb_pb_{sender_id}_{ts}"
                    events.append({
                        "page_id": page_id,
                        "sender_id": sender_id,
                        "message_id": mid,
                        "content": title,
                        "message_type": "text",
                    })

    return events


def handle_facebook_webhook_payload(payload):
    """
    Xử lý toàn bộ payload webhook Facebook:
    - Trích xuất các sự kiện tin nhắn khách gửi
    - Tra cứu tên hiển thị khách hàng (nếu chưa lưu trong DB)
    - Đưa vào process_inbound_message() để tạo/mở lại Ticket + chạy Gemini AI nền
    """
    events = extract_facebook_events(payload)
    processed = []

    for ev in events:
        page_id = ev["page_id"]
        sender_id = ev["sender_id"]
        conversation_id_ext = f"fb_{page_id}_{sender_id}"

        # Kiểm tra xem đã có tên thật của khách trong DB chưa để tránh gọi Graph API lặp lại
        existing_identity = ChannelIdentity.objects.filter(
            platform="facebook",
            external_account_id=page_id,
            external_customer_id=sender_id,
        ).first()

        display_name = ""
        if existing_identity and existing_identity.display_name and not existing_identity.display_name.startswith("Facebook User "):
            display_name = existing_identity.display_name
        else:
            fetched_name = fetch_facebook_user_name(sender_id, page_id=page_id)
            display_name = fetched_name or f"Facebook User {sender_id}"

        result = process_inbound_message(
            platform="facebook",
            external_account_id=page_id,
            external_conversation_id=conversation_id_ext,
            external_customer_id=sender_id,
            external_message_id=ev["message_id"],
            content=ev["content"],
            display_name=display_name,
            message_type=ev["message_type"],
        )
        processed.append(result)

    return processed
