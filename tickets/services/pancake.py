import logging
import os
import re
import time

import requests

logger = logging.getLogger(__name__)

PANCAKE_PUBLIC_API_BASE = "https://pages.fm/api/public_api/v1"


def get_pancake_shopee_config():
    page_id = os.getenv("PANCAKE_SHOPEE_PAGE_ID", "").strip()
    token = os.getenv("PANCAKE_SHOPEE_ACCESS_TOKEN", "").strip()
    return page_id, token


def detect_platform_from_pancake_page(page_id):
    pid = str(page_id or "").strip().lower()
    if pid.startswith(("spo_", "sp_")):
        return "shopee"
    if pid.startswith(("igo_", "ig_")):
        return "instagram"
    configured_shopee_pid, _ = get_pancake_shopee_config()
    if configured_shopee_pid and pid == configured_shopee_pid.lower():
        return "shopee"
    return "facebook"


def _strip_html(text):
    if not text or not isinstance(text, str):
        return ""
    clean = re.sub(r"<br\s*/?>", "\n", text, flags=re.IGNORECASE)
    clean = re.sub(r"<[^>]+>", "", clean)
    return clean.strip()


def _extract_rich_message(rich_msg):
    """Trích xuất thẻ sản phẩm / đơn hàng Shopee từ trường rich_message của Pancake."""
    if not isinstance(rich_msg, dict):
        return "", "text"
    rtype = str(rich_msg.get("type") or "").lower()
    if "product" in rtype:
        name = str(rich_msg.get("name") or rich_msg.get("title") or "").strip()
        images = rich_msg.get("images") or []
        img_url = str(images[0]).strip() if isinstance(images, list) and images else ""
        if name and img_url:
            return f"[Hình ảnh: {img_url}] [Sản phẩm Shopee: {name}]", "product"
        if name:
            return f"[Sản phẩm Shopee: {name}]", "product"
        return "[Sản phẩm Shopee]", "product"
    if "order" in rtype:
        order_sn = str(rich_msg.get("order_sn") or rich_msg.get("id") or "").strip()
        return (f"[Đơn hàng Shopee #{order_sn}]" if order_sn else "[Thông tin đơn hàng Shopee]"), "order"
    return "", "text"


def _extract_pancake_attachments(attachments):
    parts = []
    msg_type = "text"
    if not isinstance(attachments, list):
        return parts, msg_type

    for att in attachments:
        if not isinstance(att, dict):
            continue
        atype = str(att.get("type") or att.get("mime_type") or "").lower()
        url = str(att.get("url") or att.get("file_url") or att.get("image_data", {}).get("url") or "").strip()

        if "sticker" in atype:
            msg_type = "sticker"
            parts.append(f"[Nhãn dán: {url}]" if url else "[Nhãn dán]")
        elif "image" in atype or "photo" in atype:
            msg_type = "image"
            parts.append(f"[Hình ảnh: {url}]" if url else "[Hình ảnh]")
        elif "video" in atype:
            msg_type = "video"
            parts.append("[Video clip]")
        elif "audio" in atype:
            msg_type = "audio"
            parts.append("[Tin nhắn thoại]")
        elif "order" in atype:
            msg_type = "order"
            parts.append("[Thông tin đơn hàng Shopee]")
        elif url:
            msg_type = "file"
            parts.append("[Tệp đính kèm]")
    return parts, msg_type


def send_pancake_message(page_id, conversation_id, content, access_token=""):
    """Gửi tin nhắn trả lời ra khách hàng thông qua Pancake Public API v1."""
    cfg_page_id, cfg_token = get_pancake_shopee_config()
    pid = str(page_id or cfg_page_id).strip()
    token = str(access_token or cfg_token).strip()

    if not pid or not token:
        raise RuntimeError("Chưa cấu hình PANCAKE_SHOPEE_PAGE_ID hoặc PANCAKE_SHOPEE_ACCESS_TOKEN trong .env.")
    if not conversation_id:
        raise RuntimeError("Thiếu conversation_id của Pancake.")

    url = f"{PANCAKE_PUBLIC_API_BASE}/pages/{pid}/conversations/{conversation_id}/messages"
    resp = requests.post(
        url,
        params={"page_access_token": token, "access_token": token},
        json={
            "action": "reply_inbox",
            "message": content.strip(),
        },
        timeout=20,
    )
    try:
        data = resp.json() if resp.content else {}
    except ValueError:
        data = {}

    if resp.ok and data.get("success", True) is not False:
        msg_obj = data.get("data") if isinstance(data.get("data"), dict) else data
        msg_id = msg_obj.get("id") or msg_obj.get("message_id") or f"pk_out_{int(time.time() * 1000)}"
        return str(msg_id)

    err_msg = data.get("message") or data.get("error") or resp.text[:250]
    raise RuntimeError(f"Pancake API báo lỗi (HTTP {resp.status_code}): {err_msg}")


def fetch_pancake_conversations(page_id="", access_token="", since_ts=None, until_ts=None, page_size=20, page_number=1):
    """Lấy danh sách hội thoại gần đây từ Pancake Public API (ưu tiên v2, dự phòng v1)."""
    cfg_page_id, cfg_token = get_pancake_shopee_config()
    pid = str(page_id or cfg_page_id).strip()
    token = str(access_token or cfg_token).strip()
    if not pid or not token:
        raise RuntimeError("Thiếu PANCAKE_SHOPEE_PAGE_ID hoặc PANCAKE_SHOPEE_ACCESS_TOKEN.")

    # Thử v2 trước (không bị giới hạn since/until và trả về hội thoại mới nhất)
    try:
        v2_resp = requests.get(
            f"https://pages.fm/api/public_api/v2/pages/{pid}/conversations",
            params={
                "page_access_token": token,
                "page_size": page_size,
            },
            timeout=15,
        )
        v2_data = v2_resp.json() if v2_resp.content else {}
        if v2_resp.ok and v2_data.get("success", True) is not False:
            return v2_data.get("conversations") or v2_data.get("data") or []
    except Exception:
        pass

    now_ts = int(until_ts or time.time())
    start_ts = int(since_ts if since_ts is not None else (now_ts - 7 * 86400))

    resp = requests.get(
        f"{PANCAKE_PUBLIC_API_BASE}/pages/{pid}/conversations",
        params={
            "page_access_token": token,
            "access_token": token,
            "since": start_ts,
            "until": now_ts + 3600,
            "page_number": page_number,
            "page_size": page_size,
            "order_by": "updated_at",
        },
        timeout=15,
    )
    data = resp.json() if resp.content else {}
    if not resp.ok or data.get("success", True) is False:
        err_msg = data.get("message") or data.get("error") or resp.text[:250]
        raise RuntimeError(f"Pancake API (conversations) HTTP {resp.status_code}: {err_msg}")

    return data.get("conversations") or data.get("data") or []


def fetch_pancake_conversation_messages(conversation_id, customer_id="", page_id="", access_token="", page_number=1):
    """Lấy danh sách tin nhắn trong 1 hội thoại từ Pancake Public API v1."""
    cfg_page_id, cfg_token = get_pancake_shopee_config()
    pid = str(page_id or cfg_page_id).strip()
    token = str(access_token or cfg_token).strip()
    if not pid or not token:
        raise RuntimeError("Thiếu PANCAKE_SHOPEE_PAGE_ID hoặc PANCAKE_SHOPEE_ACCESS_TOKEN.")

    params = {
        "page_access_token": token,
        "access_token": token,
        "page_number": page_number,
        "current_count": 0,
    }
    if customer_id:
        params["customer_id"] = str(customer_id)

    resp = requests.get(
        f"{PANCAKE_PUBLIC_API_BASE}/pages/{pid}/conversations/{conversation_id}/messages",
        params=params,
        timeout=15,
    )
    data = resp.json() if resp.content else {}
    if not resp.ok or data.get("success", True) is False:
        err_msg = data.get("message") or data.get("error") or resp.text[:250]
        raise RuntimeError(f"Pancake API (messages) HTTP {resp.status_code}: {err_msg}")

    return data.get("messages") or data.get("data") or []
