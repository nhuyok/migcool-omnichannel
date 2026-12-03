import json
import logging
import os
import re
import threading
import time
from datetime import timedelta

import requests

logger = logging.getLogger(__name__)

ENGINE_VERSION = "hybrid-v7"
SESSION_GAP_HOURS = 4

PLATFORM_LABELS = {
    "shopee": "Shopee",
    "facebook": "Facebook",
    "instagram": "Instagram",
    "telegram": "Telegram",
    "zalo": "Zalo",
    "tiktok_shop": "TikTok Shop",
    "tiktok": "TikTok Shop",
}

GREETING_ONLY_REGEX = re.compile(
    r"^(?:/start|/help|hi+|he+llo+|he+lo+|hê\s*lô|hi\s*lô|lô+|alo+|a\s*lô+|chào(\s+shop|\s+bạn|\s+ad|\s+em|\s+anh|\s+chị)?|xin\s+chào(\s+shop)?|shop\s+ơi+|ad\s+ơi+|em\s+ơi+|chị\s+ơi+|anh\s+ơi+|test|ok+|oke+|okay|ok\s*bye|bye+|tạm\s*biệt|cảm\s*ơn(\s+shop|\s+nhé|\s+ạ|\s+nhiều|\s+em)?|thanks?|thank\s*you|dạ|vâng|ừ|uhm?|đỉnh\s*vãi|vãi|\.+|!+|\?+)$",
    re.IGNORECASE,
)


def _truncate_smart(text, max_len=68):
    clean = " ".join(str(text or "").split()).strip()
    if len(clean) <= max_len:
        return clean
    cut = clean[: max_len - 1].rsplit(" ", 1)[0].strip()
    if len(cut) < max_len // 2:
        cut = clean[: max_len - 1].strip()
    return f"{cut}…"


def _extract_product_name(text):
    m = re.search(r"\[Sản phẩm Shopee:\s*([^\]]+)\]", str(text or ""), flags=re.IGNORECASE)
    return m.group(1).strip() if m else ""


def format_message_preview(content, direction="inbound", max_len=80):
    """Định dạng tin nhắn cuối cùng cho cột danh sách hội thoại (sạch URL, ngắn gọn, dễ đọc)."""
    raw = str(content or "").strip()
    if not raw:
        return ""

    prefix = "Bạn: " if direction == "outbound" else ""

    prod_name = _extract_product_name(raw)
    has_img = bool(re.search(r"\[Hình ảnh(?::[^\]]*)?\]", raw, flags=re.IGNORECASE))
    sticker_m = re.search(r"\[Nhãn dán(?::[^\]]*)?\]\s*(.*)", raw, flags=re.IGNORECASE)
    order_m = re.search(r"\[(Đơn hàng Shopee[^\]]*|Thông tin đơn hàng Shopee)\]", raw, flags=re.IGNORECASE)

    # Xóa các thẻ kỹ thuật có chứa URL khỏi phần chữ hiển thị
    plain = re.sub(r"\[(?:Hình ảnh|Nhãn dán|Sản phẩm Shopee|Đơn hàng Shopee|Thông tin đơn hàng Shopee)[^\]]*\]", "", raw, flags=re.IGNORECASE)
    plain = " ".join(plain.split()).strip()

    if prod_name:
        body = f"🛍️ {plain}" if plain else f"🛍️ Sản phẩm: {prod_name}"
    elif order_m:
        body = f"📦 {plain or order_m.group(1)}"
    elif sticker_m and not plain:
        body = "🏷️ Đã gửi nhãn dán"
    elif has_img:
        body = f"🖼️ {plain}" if plain else "🖼️ Đã gửi hình ảnh"
    else:
        body = plain or raw

    return _truncate_smart(f"{prefix}{body}", max_len=max_len)


def build_provisional_ticket_title(content, platform="", customer_name="", max_len=68):
    """
    Tạo tiêu đề Ticket tạm thời sạch đẹp ngay lúc vừa nhận tin đầu tiên (<1ms):
    - Không chứa URL ảnh/sticker
    - Không lấy '/start', 'hi lô', 'chào shop', 'lô' làm tiêu đề Ticket
    """
    raw = str(content or "").strip()
    plat_label = PLATFORM_LABELS.get(str(platform or "").lower(), "Khách hàng")
    cust_clean = str(customer_name or "").strip()

    prod_name = _extract_product_name(raw)
    plain = re.sub(r"\[(?:Hình ảnh|Nhãn dán|Sản phẩm Shopee|Đơn hàng Shopee|Thông tin đơn hàng Shopee)[^\]]*\]", "", raw, flags=re.IGNORECASE)
    plain = re.sub(r"https?://\S+", "", plain)
    plain = " ".join(plain.split()).strip()

    if plain and not GREETING_ONLY_REGEX.match(plain) and len(plain) >= 5:
        first_char = plain[0].upper() + plain[1:]
        return _truncate_smart(first_char, max_len=max_len)

    if prod_name:
        return _truncate_smart(f"Hỏi về sản phẩm: {prod_name}", max_len=max_len)

    if cust_clean and not cust_clean.lower().startswith(("facebook user ", "shopee user ", "telegram user ")):
        return _truncate_smart(f"Hỗ trợ khách {cust_clean} ({plat_label})", max_len=max_len)
    return _truncate_smart(f"Yêu cầu hỗ trợ mới từ {plat_label}", max_len=max_len)


def build_rule_ticket_title(session_msgs, intent, sub_intent, order_ref="", platform="", customer_name="", max_len=68):
    """Tạo tiêu đề Ticket ngắn gọn từ phiên hội thoại khi dùng rule fallback."""
    prod_name = ""
    meaningful_texts = []
    for m in session_msgs:
        if getattr(m, "direction", "inbound") != "inbound":
            continue
        raw = str(getattr(m, "content", "") or "")
        if not prod_name:
            prod_name = _extract_product_name(raw)
        plain = re.sub(r"\[(?:Hình ảnh|Nhãn dán|Sản phẩm Shopee|Đơn hàng Shopee|Thông tin đơn hàng Shopee)[^\]]*\]", "", raw, flags=re.IGNORECASE)
        plain = re.sub(r"https?://\S+", "", plain)
        plain = " ".join(plain.split()).strip()
        if plain and not GREETING_ONLY_REGEX.match(plain) and len(plain) >= 5:
            meaningful_texts.append(plain)

    if prod_name:
        short_prod = _truncate_smart(prod_name, max_len=38)
        if intent == "Khiếu nại":
            return _truncate_smart(f"Khiếu nại sản phẩm: {short_prod}", max_len=max_len)
        return _truncate_smart(f"Tư vấn sản phẩm: {short_prod}", max_len=max_len)

    if order_ref:
        if intent == "Khiếu nại":
            return _truncate_smart(f"Khiếu nại đơn hàng {order_ref}", max_len=max_len)
        return _truncate_smart(f"Tra cứu tiến độ đơn hàng {order_ref}", max_len=max_len)

    if meaningful_texts:
        # Chỉ lấy câu thực sự có ý nghĩa (>= 3 từ và >= 10 ký tự), ưu tiên câu có nội dung rõ ràng nhất
        rich_texts = [t for t in meaningful_texts if len(t.split()) >= 3 and len(t) >= 10]
        if rich_texts:
            sample = max(rich_texts[-5:], key=lambda s: len(s))
            if intent == "Khiếu nại" and not sample.lower().startswith("khiếu nại"):
                if len(sample) <= 44:
                    return _truncate_smart(f"Khiếu nại: {sample}", max_len=max_len)
                return _truncate_smart(f"{sub_intent or 'Khiếu nại khách hàng'}: {sample}", max_len=max_len)
            return _truncate_smart(sample[0].upper() + sample[1:], max_len=max_len)

    if intent == "Khiếu nại":
        label = sub_intent or "Khiếu nại đơn hàng / dịch vụ"
        return _truncate_smart(f"{label} — {customer_name}" if customer_name else label, max_len=max_len)

    return build_provisional_ticket_title("", platform=platform, customer_name=customer_name, max_len=max_len)


def should_auto_update_ticket_title(ticket, proposed_title):
    """Chỉ tự động cập nhật tiêu đề Ticket nếu hợp lệ, không chứa URL, và không ghi đè tiêu đề nhân viên tự sửa."""
    if not ticket or not proposed_title:
        return False
    clean_new = re.sub(r"https?://\S+", "", str(proposed_title)).strip()
    clean_new = " ".join(clean_new.split()).strip(" -–—:\"'")
    if len(clean_new) < 6:
        return False
    clean_new = _truncate_smart(clean_new, max_len=72)
    cur_title = str(ticket.title or "").strip()
    if cur_title == clean_new:
        return False

    # Kiểm tra tiêu đề hiện tại có phải là tiêu đề tự sinh / xấu (tin chào hỏi, URL ảnh, hoặc tiêu đề AI lần trước)
    low = cur_title.lower()
    is_ugly_or_auto = (
        not cur_title
        or len(cur_title) > 78
        or "http://" in low
        or "https://" in low
        or low.startswith(("[hình ảnh", "[nhãn dán", "[sản phẩm", "hỏi về sản phẩm:", "hỗ trợ khách ", "yêu cầu hỗ trợ mới từ ", "liên hệ mới từ "))
        or bool(GREETING_ONLY_REGEX.match(cur_title))
        or (ticket.description and cur_title == str(ticket.description).strip()[:150])
    )
    if is_ugly_or_auto:
        return True

    # Hoặc trùng với tiêu đề AI lần trước đã tự gán (tức nhân viên chưa tự sửa tay)
    prev_ai = ticket.ai_analyses.order_by("-id").first()
    if prev_ai and isinstance(prev_ai.raw_result, dict):
        prev_auto = str(prev_ai.raw_result.get("applied_ticket_title") or prev_ai.raw_result.get("ticket_title") or "").strip()
        if prev_auto and cur_title == prev_auto:
            return True

    return False

# Quản lý tác vụ chạy nền Gemini AI theo từng conversation (chống lag & gom cụm tin nhắn)
_ai_refresh_lock = threading.Lock()
_ai_active_convos = set()
_ai_pending_rerun = set()

# Danh sách biểu tượng cảm xúc (Emoji)
STRONG_NEGATIVE_EMOJIS = [
    "😡", "🤬", "👿", "🖕", "💩", "🤮", "💢", "💥", "💀", "☠️",
]

MILD_NEGATIVE_EMOJIS = [
    "😠", "😤", "👎", "💔", "🤢", "😒", "🙄",
    "🤦‍♂️", "🤦‍♀️", "🤦", "😭", "😢", "😿", "😞", "😔", "😫", "😩",
]

NEGATIVE_EMOJIS = STRONG_NEGATIVE_EMOJIS + MILD_NEGATIVE_EMOJIS

POSITIVE_EMOJIS = [
    "😊", "🥰", "😍", "❤️", "💖", "💕", "💗", "💓", "👍", "👏", "🥳", "🔥",
    "⭐", "🌟", "✨", "💯", "🤩", "😻", "🙆‍♂️", "🙆‍♀️", "🙆", "🙏", "🤝",
    "💐", "🌸", "😘", "😚", "✌️", "🏆", "🥇", "😄", "😁", "👌",
]

# Cụm từ nhận diện SỰ CỐ / KHIẾU NẠI NGHIÊM TRỌNG (bản chất là Khiếu nại dù khách nói lịch sự hay gắt)
SEVERE_COMPLAINT_PHRASES = [
    "hỏng", "rách", "bung chỉ", "xước", "ố vàng", "vết ố", "bẩn", "ố bẩn", "hàng hư", "bị hư", "bị lỗi", "hàng lỗi",
    "sai mẫu", "sai size", "sai màu", "giao sai", "nhầm hàng", "nhầm mẫu", "nhầm size",
    "thiếu hàng", "giao thiếu", "không đủ hàng", "không giống hình", "hàng dỏm",
    "kém chất lượng", "đồ giả", "hàng fake", "không như quảng cáo",
    "đổi hàng", "đổi size", "trả hàng", "hoàn tiền", "trả tiền", "bồi thường", "đền bù", "đổi trả",
    "huỷ đơn", "hủy đơn", "bom hàng", "bùng hàng", "lạc đơn", "thất lạc",
    "lừa đảo", "treo đầu dê", "khiếu nại", "tẩy chay", "bóc phốt", "tố cáo",
]

# Cụm từ thể hiện sự sốt ruột / bực bội / phàn nàn nhẹ về tốc độ hoặc phục vụ
FRUSTRATION_PHRASES = [
    "giao hàng lâu", "giao lâu", "giao hơi lâu", "hơi lâu", "quá lâu", "mãi chưa", "mãi không", "lâu thế", "lâu quá",
    "lâu rồi", "mấy ngày rồi", "chờ lâu", "đợi mãi",
    "hối giao", "giục ship", "chờ cả tuần", "chờ mòn mỏi", "tại sao chưa", "chưa nhận được",
    "chưa giao", "không giao", "ship lâu", "giao chậm", "hơi chậm", "lâu nhận", "chậm trễ", "chậm quá",
    "không rep", "k rep", "ko rep", "kh rep", "không trả lời", "trả lời chậm", "đợi lâu",
    "thất vọng", "bực mình", "đang bực", "bực lắm", "rất bực", "tệ hại", "quá tệ",
    "làm ăn như", "chán quá", "chật ních", "rộng thùng thình", "mất dạy", "bố láo", "vớ vẩn", "điên",
]

# Cụm từ lịch sự (dùng để phân biệt báo lỗi lịch sự vs khiếu nại bức xúc)
POLITE_PHRASES = [
    "giúp mình", "giúp em", "hỗ trợ giúp", "nhé ạ", "nhé", "với ạ", "dạ", "ạ", "shop ơi", "ad ơi", "nhờ shop",
]

COMPLAINT_PHRASES = SEVERE_COMPLAINT_PHRASES + FRUSTRATION_PHRASES

# Từ khóa nhạy cảm / chửi thề / bức xúc mạnh
PROFANITY_REGEX = re.compile(
    r"(?:\b(ngu|chó|cút|cl|cmm|dcm|đm|đkm|con mẹ|vãi\s*l|vl|vcl|đéo|mất dạy|bố láo|lừa đảo|rác|điên)\b)",
    re.IGNORECASE,
)

MILD_ANGER_REGEX = re.compile(
    r"(?:\b(bực|tệ|chán|dở|ức chế|bực mình|thất vọng|khó chịu|sốt ruột)\b)",
    re.IGNORECASE,
)

# Cụm từ hỏi tiến độ / tra cứu đơn hàng (khách có thể sốt ruột nhưng ý định chính là hỏi thông tin đơn)
ORDER_TRACKING_PHRASES = [
    "đến đâu rồi", "tới đâu rồi", "ở đâu rồi", "đang ở đâu", "đi tới đâu", "đi đến đâu",
    "kiểm tra đơn", "check đơn", "tra cứu đơn", "tình trạng đơn", "tiến độ giao", "tiến độ đơn",
    "bao giờ giao", "khi nào giao", "bao giờ nhận", "khi nào nhận", "mấy ngày nữa",
    "giao chưa", "đã giao chưa", "ship chưa", "gửi hàng chưa", "mã vận đơn", "mã đơn",
    "xem giúp đơn", "xem hộ đơn", "đơn của mình", "đơn của tôi", "đơn hàng của",
]

# Cụm từ nhận diện Tư vấn (Consultations / Inquiries)
CONSULTATION_PHRASES = [
    "giá", "nhiêu", "bao nhiêu", "bnhieu", "mẫu", "size", "kích cỡ", "form", "bảng size",
    "chiều cao", "cân nặng", "chất liệu", "vải", "cotton", "co giãn", "còn hàng", "hết hàng",
    "ảnh thật", "video thật", "feedback", "review", "mặc đẹp", "hợp không", "tư vấn",
    "cho mình hỏi", "cho em hỏi", "shop ơi", "ad ơi", "đặt mua", "chốt đơn", "mua",
    "giảm giá", "khuyến mãi", "freeship", "voucher", "mã giảm", "ship bao nhiêu", "ship về",
    "bao lâu thì nhận", "kiểm tra hàng", "đồng kiểm", "xem hàng", "thử hàng", "chào shop",
    "hello", "hi", "alo", "inbox", "ib", "xem mẫu", "hướng dẫn",
]

# Cụm từ tích cực mạnh (hài lòng / cảm ơn / khen ngợi)
STRONG_POSITIVE_PHRASES = [
    "hài lòng", "cảm ơn", "cám ơn", "thank", "thanks", "tuyệt vời", "xuất sắc",
    "rất ưng", "rất đẹp", "rất thích", "nhiệt tình", "chu đáo", "giao nhanh", "uy tín",
    "đúng mẫu", "vừa vặn", "10 điểm", "5 sao", "yêu shop", "chất lượng tốt", "chất lượng cao",
    "dễ thương", "ổn áp", "ok rồi cảm ơn", "đã nhận được hàng", "ưng ý", "quá đẹp",
]

# Cụm từ xác nhận / dịu lại nhẹ (không đủ để át chửi bới nếu cùng câu có vế tiêu cực)
SOFT_POSITIVE_PHRASES = [
    "ok em", "ok e", "oke em", "oke e", "ok shop", "oke shop", "k sao", "ko sao", "không sao",
    "được rồi", "dc rồi", "đc rồi", "vâng ạ", "dạ ok", "dạ vâng", "rồi ok", "đẹp", "ưng", "thích",
]

# Liên từ chuyển ý ngược (vế sau thường là cảm xúc thực sự)
CONTRAST_SPLIT_REGEX = re.compile(
    r"\b(?:nhưng mà|nhưng|nma|nhma|tuy nhiên|cơ mà|mà sao)\b",
    re.IGNORECASE,
)

ORDER_REF_REGEX = re.compile(r"\b(mc\d+|dh\d+|#\d{3,})\b", re.IGNORECASE)


def _extract_order_ref(text):
    match = ORDER_REF_REGEX.search(text or "")
    return match.group(1).upper() if match else ""


def _normalize_analysis_result(data, raw_content=""):
    """Chuẩn hóa kết quả trả về từ LLM hoặc rule-based về đúng chuẩn dữ liệu hệ thống."""
    intent_raw = str(data.get("predicted_intent") or "").lower()
    if any(k in intent_raw for k in ["khiếu nại", "phàn nàn", "complaint"]):
        intent = "Khiếu nại"
    else:
        intent = "Tư vấn"

    sentiment_raw = str(data.get("sentiment") or "").lower()
    if any(k in sentiment_raw for k in ["tiêu cực", "negative", "bad"]):
        sentiment = "Tiêu cực"
    elif any(k in sentiment_raw for k in ["tích cực", "positive", "good"]):
        sentiment = "Tích cực"
    else:
        sentiment = "Trung tính"

    urgency_raw = str(data.get("urgency") or "medium").lower()
    if urgency_raw not in {"low", "medium", "high", "critical"}:
        urgency_raw = "high" if sentiment == "Tiêu cực" else "medium"

    data["predicted_intent"] = intent
    data["sentiment"] = sentiment
    data["urgency"] = urgency_raw
    data["engine_version"] = ENGINE_VERSION
    if not data.get("extracted_order_reference") and raw_content:
        data["extracted_order_reference"] = _extract_order_ref(raw_content)

    # Chuẩn hóa mảng suggested_replies (3 gợi ý khác nhau theo đúng ngữ cảnh khách nhắn)
    raw_replies = data.get("suggested_replies")
    replies = []
    if isinstance(raw_replies, list):
        for item in raw_replies:
            s = str(item or "").strip()
            if s and s not in replies:
                replies.append(s)
    primary = str(data.get("suggested_reply") or "").strip()
    if primary and primary not in replies:
        replies.insert(0, primary)
    if replies:
        data["suggested_replies"] = replies[:4]
        data["suggested_reply"] = replies[0]
    else:
        data["suggested_replies"] = []

    raw_title = str(data.get("ticket_title") or "").strip()
    if raw_title:
        clean_title = re.sub(r"https?://\S+", "", raw_title)
        clean_title = re.sub(r"\[(?:Hình ảnh|Nhãn dán)[^\]]*\]", "", clean_title, flags=re.IGNORECASE)
        clean_title = " ".join(clean_title.split()).strip(" -–—:\"'")
        data["ticket_title"] = _truncate_smart(clean_title, max_len=72) if len(clean_title) >= 6 else ""
    else:
        data["ticket_title"] = ""

    return data


def _score_single_message(text):
    """
    Phân tích tín hiệu cảm xúc và nghiệp vụ của 1 tin nhắn khách hàng.
    Xử lý tốt câu có 2 vế đối lập (VD: "ok em k sao, nma shop giao lâu quá").
    """
    raw = (text or "").strip()
    lower = raw.lower()

    # Nếu có liên từ chuyển ý ngược ("nhưng", "nma", ...), ưu tiên kiểm tra vế sau
    parts = CONTRAST_SPLIT_REGEX.split(lower)
    dominant_lower = parts[-1].strip() if len(parts) > 1 and parts[-1].strip() else lower

    has_strong_neg_emoji = any(emo in raw for emo in STRONG_NEGATIVE_EMOJIS)
    has_mild_neg_emoji = any(emo in raw for emo in MILD_NEGATIVE_EMOJIS)
    has_pos_emoji = any(emo in raw for emo in POSITIVE_EMOJIS)

    is_sticker = "[nhãn dán" in lower or "[sticker" in lower
    sticker_angry = is_sticker and any(e in raw for e in ["😡", "🤬", "😠", "👎", "💔", "😭", "👿"])
    sticker_happy = is_sticker and any(e in raw for e in ["❤️", "👍", "🥰", "😊", "🔥", "🎉", "😍"])

    has_profanity = bool(PROFANITY_REGEX.search(lower))
    has_mild_anger = bool(MILD_ANGER_REGEX.search(lower))

    severe_complaints = [p for p in SEVERE_COMPLAINT_PHRASES if p in lower]
    frustrations = [p for p in FRUSTRATION_PHRASES if p in lower]
    order_tracking = [p for p in ORDER_TRACKING_PHRASES if p in lower]
    consultations = [p for p in CONSULTATION_PHRASES if p in lower]
    strong_positives = [p for p in STRONG_POSITIVE_PHRASES if p in dominant_lower]
    soft_positives = [p for p in SOFT_POSITIVE_PHRASES if p in dominant_lower]
    is_polite = any(p in lower for p in POLITE_PHRASES)

    # Tính điểm cảm xúc của riêng tin nhắn này trong [-1.0, +1.0]
    neg_strength = 0.0
    if has_profanity:
        neg_strength = max(neg_strength, 0.92)
    if has_strong_neg_emoji or sticker_angry:
        neg_strength = max(neg_strength, 0.85)
    if frustrations:
        # Không cộng dồn quá tay các cụm trùng lấp trong cùng 1 câu (VD: "giao hơi lâu" chứa "hơi lâu")
        unique_frustrations = [
            p for p in frustrations
            if not any(p != other and p in other for other in frustrations)
        ]
        neg_strength = max(neg_strength, min(0.75, 0.42 + 0.12 * len(unique_frustrations)))
    if has_mild_anger or has_mild_neg_emoji:
        neg_strength = max(neg_strength, 0.50)
    if severe_complaints:
        # Nếu khách báo lỗi/đổi trả bằng giọng lịch sự, không chửi/không giận -> chỉ hơi không hài lòng nhẹ (-0.18 -> Trung tính)
        if is_polite and not has_profanity and not has_strong_neg_emoji and not has_mild_anger and not frustrations:
            neg_strength = max(neg_strength, 0.18)
        else:
            neg_strength = max(neg_strength, min(0.85, 0.48 + 0.14 * len(severe_complaints)))

    pos_strength = 0.0
    if strong_positives:
        pos_strength = max(pos_strength, min(0.90, 0.65 + 0.10 * len(strong_positives)))
    if has_pos_emoji or sticker_happy:
        pos_strength = max(pos_strength, 0.65)
    if soft_positives and neg_strength == 0.0:
        pos_strength = max(pos_strength, 0.28)

    # Nếu trong cùng 1 câu có cả tiêu cực và tích cực, tiêu cực thắng (đặc biệt sau "nhưng/nma")
    if neg_strength > 0.0:
        polarity = -neg_strength if pos_strength < 0.6 else -(neg_strength * 0.7)
        tone = "negative"
    elif pos_strength >= 0.55:
        polarity = pos_strength
        tone = "strong_positive"
    elif pos_strength > 0.0:
        polarity = pos_strength
        tone = "soft_positive"
    else:
        polarity = 0.0
        tone = "neutral"

    return {
        "polarity": polarity,
        "tone": tone,
        "has_profanity": has_profanity,
        "has_strong_neg_emoji": has_strong_neg_emoji or sticker_angry,
        "has_mild_neg_emoji": has_mild_neg_emoji,
        "has_mild_anger": has_mild_anger,
        "severe_complaints": severe_complaints,
        "frustrations": frustrations,
        "order_tracking": order_tracking,
        "consultations": consultations,
        "strong_positives": strong_positives,
        "soft_positives": soft_positives,
    }


def _extract_active_session(messages):
    """
    Lọc ra phiên hội thoại hiện tại (cắt phiên nếu khoảng cách giữa 2 tin nhắn > SESSION_GAP_HOURS).
    Giúp cảm xúc cũ từ nhiều ngày trước không 'ám' sang lần hỏi mua mới hôm nay.
    """
    if not messages:
        return []
    session = [messages[-1]]
    gap = timedelta(hours=SESSION_GAP_HOURS)
    for idx in range(len(messages) - 2, -1, -1):
        prev_msg = messages[idx]
        next_msg = messages[idx + 1]
        if prev_msg.created_at and next_msg.created_at:
            if (next_msg.created_at - prev_msg.created_at) > gap:
                break
        session.append(prev_msg)
    session.reverse()
    return session


def _format_transcript_for_llm(session_msgs):
    """Chỉ trích xuất tin nhắn CỦA KHÁCH HÀNG (inbound) — tuyệt đối không đưa tin nhân viên CSKH vào đánh giá cảm xúc."""
    lines = []
    inbound_only = [m for m in session_msgs if getattr(m, "direction", "inbound") == "inbound"]
    for m in inbound_only[-15:]:
        ts = m.created_at.strftime("%H:%M") if m.created_at else ""
        content = (m.content or "").strip()
        if content:
            lines.append(f"[Khách {ts}]: {content}")
    return "\n".join(lines)


def _call_gemini_conversation(transcript, api_key, categories=None):
    cat_names = [c.name for c in categories] if categories else ["Order Support", "Chưa phân loại"]
    configured_model = os.getenv("GEMINI_MODEL", "gemini-3.8-flash").strip() or "gemini-3.8-flash"
    prompt = f"""
Bạn là chuyên gia AI phân tích cảm xúc & ý định khách hàng thực tế cho hệ thống Migcool Omnichannel.
Dưới đây CHỈ GỒM CÁC TIN NHẮN CỦA [Khách] theo đúng trình tự thời gian (từ cũ đến mới, dòng dưới cùng là MỚI NHẤT; tin nhắn của nhân viên CSKH đã được loại bỏ hoàn toàn):

{transcript}

Danh mục hệ thống: {cat_names}

NGUYÊN TẮC PHÂN TÍCH CẢM XÚC & Ý ĐỊNH THỰC TẾ (BẮT BUỘC TUÂN THỦ):
1. CHỈ ĐÁNH GIÁ CẢM XÚC CỦA [Khách] Ở CUỐI PHIÊN HỘI THOẠI (trọng số cao nhất ở các tin nhắn mới nhất của [Khách]):
   - QUÁN TÍNH VỚI TIN TRUNG TÍNH: Nếu trước đó khách bức xúc/sốt ruột rồi các tin mới nhất chỉ hỏi thông tin ("đơn tới đâu rồi?") hoặc gửi mã đơn/SĐT ("MC2026", "0912345678") -> cảm xúc HIỆN TẠI VẪN LÀ "Tiêu cực" (vấn đề chưa xong).
   - CHUYỂN PHA KHI KHÁCH HẠ NHIỆT / CẢM ƠN (KHÔNG BẮT BUỘC phải thấy tin [Nhân viên] ở giữa vì nhân viên có thể đã gọi điện xử lý ngoài chat):
     * Nếu các tin mới nhất ở cuối của [Khách] thể hiện đã chấp nhận và gửi lời cảm ơn/hài lòng (VD: "ok em", "1 ngày nữa thôi đấy", "cảm ơn nhé", "hài lòng rồi", "❤️") và KHÔNG có lời chửi bới/phàn nàn mới nào sau đó -> BẮT BUỘC chuyển sang sentiment = "Tích cực", sentiment_trend = "recovered", urgency = "low".
     * Nếu các tin mới nhất ở cuối chỉ là đồng ý/dịu giọng nhẹ (VD: "ok em", "được rồi", "nhớ giao sớm nhé") mà chưa cảm ơn -> chuyển sang sentiment = "Trung tính", sentiment_trend = "de-escalating", urgency = "medium".
   - MỈA MAI / NÓI NGƯỢC: Nếu khách nói "ok e k sao" nhưng NGAY SAU ĐÓ lại chửi hoặc phàn nàn tiếp ("nma shop ngu vãi l", "nhưng giao lâu quá") -> cảm xúc VẪN LÀ "Tiêu cực", sentiment_trend = "escalating".

2. TÁCH BẠCH Ý ĐỊNH (predicted_intent) VÀ CẢM XÚC (sentiment):
   - predicted_intent CHỈ CHỌN 1 TRONG 2 GIÁ TRỊ: "Khiếu nại" HOẶC "Tư vấn".
   - "Khiếu nại": Có phản ánh hàng lỗi/hỏng/rách/sai mẫu/thiếu hàng, đòi đổi trả/hoàn tiền/hủy đơn/đền bù, tố lừa đảo, hoặc chửi bới/bức xúc gay gắt về giao chậm/dịch vụ.
   - "Tư vấn": Hỏi sản phẩm/giá/size, hỏi thăm, HOẶC chủ yếu hỏi tra cứu tiến độ đơn hàng (dù có hơi sốt ruột nhưng không chửi bới gay gắt và không đòi đổi trả/hoàn tiền).
   - sub_intent: Loại nhu cầu cụ thể (VD: "Tra cứu đơn hàng", "Khiếu nại giao chậm", "Khiếu nại sản phẩm", "Tư vấn sản phẩm", "Phản hồi tích cực").

VÍ DỤ CHUẨN:
- Ví dụ 1: [Khách] "bực điên", "điên lắm r đấy nhé" -> sau đó [Khách] "ok em", "1 ngày nữa thôi đấy", "cảm ơn nhé"
  => sentiment: "Tích cực", sentiment_trend: "recovered", urgency: "low", reason: "Khách từng bức xúc vì giao chậm nhưng hiện đã đồng ý chờ thêm và cảm ơn shop."
- Ví dụ 2: [Khách] "sao giao lâu vậy", "tôi đang bực lắm 😡" -> sau đó [Khách] "đơn MC2026 tới đâu rồi", "0912345678"
  => sentiment: "Tiêu cực", sentiment_trend: "stable", urgency: "critical", reason: "Khách đang bức xúc vì giao chậm và vừa gửi thông tin để kiểm tra đơn MC2026."

3. sentiment: CHỈ CHỌN 1 TRONG 3 GIÁ TRỊ: "Tiêu cực", "Trung tính", "Tích cực".
4. sentiment_score: số thực từ -1.0 (rất tiêu cực) đến 1.0 (rất tích cực).
5. sentiment_trend: CHỈ CHỌN 1 TRONG 4 GIÁ TRỊ: "escalating", "de-escalating", "recovered", "stable".
6. reason: 1 câu tiếng Việt ngắn gọn (tối đa 22 từ) mô tả chính xác diễn biến đến thời điểm HIỆN TẠI.
7. urgency: BẮT BUỘC phân tầng chặt chẽ theo 4 mức:
   - "critical": Khiếu nại sự cố nặng (hàng lỗi/rách/giao sai/thiếu hàng/đòi hoàn tiền) HOẶC khách chửi bới, đe dọa, bức xúc gay gắt (sentiment = "Tiêu cực").
   - "high": Khách phàn nàn giao chậm/sốt ruột (sentiment = "Tiêu cực") HOẶC phản ánh sự cố/đổi trả nhưng giữ thái độ bình tĩnh (predicted_intent = "Khiếu nại", sentiment = "Trung tính").
   - "medium": Hỏi tư vấn sản phẩm, giá, size hoặc tra cứu tiến độ đơn hàng bình thường (sentiment = "Trung tính").
   - "low": Khách hài lòng, cảm ơn, khen ngợi hoặc đã dịu lại/chấp nhận phương án hỗ trợ (sentiment = "Tích cực").
8. suggested_replies: Mảng GỒM ĐÚNG 3 câu trả lời gợi ý CSKH Migcool bằng tiếng Việt, bám sát ĐÚNG nội dung tin nhắn gần nhất của khách (KHÔNG dùng câu chung chung), với 3 phong cách khác nhau để nhân viên chọn:
   - Câu 1: Ngắn gọn, thân thiện, đi thẳng vào ý khách vừa nhắn.
   - Câu 2: Chi tiết hơn, chủ động cam kết / cung cấp bước hỗ trợ tiếp theo rõ ràng.
   - Câu 3: Giọng chăm sóc tận tâm / đề xuất giải pháp bổ sung hoặc kết nối hỗ trợ tiếp nếu khách cần.
9. suggested_reply: Giống câu 1 trong suggested_replies.
10. ticket_title: Tiêu đề Ticket tóm tắt ngắn gọn vấn đề cốt lõi của phiên hội thoại bằng tiếng Việt (từ 5 đến 11 từ, tối đa 65 ký tự, KHÔNG chứa URL/link ảnh, KHÔNG copy nguyên văn tin chào hỏi như "/start", "hi", "chào shop", "lô"). Ví dụ: "Khiếu nại sản phẩm Áo Sơ Mi bị lỗi", "Tư vấn chọn size áo sơ mi nữ", "Tra cứu tiến độ giao đơn MC5088", "Khiếu nại thái độ và chất lượng phục vụ". Nếu khách mới chỉ chào hỏi chưa nêu vấn đề cụ thể (nhưng có gửi thẻ sản phẩm thì nêu tên sản phẩm ngắn gọn), ghi dạng "Tư vấn sản phẩm Áo Sơ Mi Trắng/Đen" hoặc "Khách liên hệ cần hỗ trợ chung".

Xuất ra DUY NHẤT JSON hợp lệ:
{{
  "ticket_title": "Tiêu đề Ticket ngắn gọn 5-11 từ bằng tiếng Việt",
  "predicted_intent": "Khiếu nại hoặc Tư vấn",
  "sub_intent": "Loại nhu cầu cụ thể",
  "sentiment": "Tiêu cực hoặc Trung tính hoặc Tích cực",
  "sentiment_score": 0.65,
  "sentiment_trend": "escalating | de-escalating | recovered | stable",
  "reason": "Giải thích ngắn gọn theo đúng diễn biến đến cuối hội thoại",
  "urgency": "low | medium | high | critical",
  "extracted_order_reference": "Mã đơn nếu có hoặc rỗng",
  "predicted_category_name": "Tên danh mục phù hợp từ {cat_names}",
  "suggested_reply": "Câu trả lời gợi ý số 1",
  "suggested_replies": [
    "Câu trả lời gợi ý số 1 (ngắn gọn, sát tin nhắn khách)",
    "Câu trả lời gợi ý số 2 (chi tiết, cam kết bước tiếp theo)",
    "Câu trả lời gợi ý số 3 (chăm sóc thêm / giải pháp hỗ trợ)"
  ],
  "confidence_score": 0.95
}}
"""
    candidate_models = []
    for m in [configured_model, "gemini-3.8-flash", "gemini-3.5-flash-lite", "gemini-2.5-flash"]:
        if m and m not in candidate_models:
            candidate_models.append(m)

    last_error = None
    for candidate_model in candidate_models:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{candidate_model}:generateContent"
        try:
            resp = requests.post(
                url,
                params={"key": api_key},
                json={
                    "contents": [{"parts": [{"text": prompt}]}],
                    "generationConfig": {
                        "temperature": 0.2,
                        "responseMimeType": "application/json",
                    },
                },
                timeout=15,
            )
            if resp.ok:
                data = resp.json()
                raw_text = (
                    data.get("candidates", [{}])[0]
                    .get("content", {})
                    .get("parts", [{}])[0]
                    .get("text", "")
                )
                clean_json = re.sub(r"^```json\s*|\s*```$", "", raw_text.strip(), flags=re.MULTILINE)
                parsed = json.loads(clean_json)
                parsed["model_name"] = candidate_model
                parsed["analysis_mode"] = "llm-context"
                return parsed
            last_error = f"{candidate_model}: HTTP {resp.status_code} - {resp.text[:200]}"
            logger.warning(f"Gemini model {last_error}")
            # Nếu key sai (400/401/403) thì dừng luôn, không cần thử thêm model khác
            if resp.status_code in (400, 401, 403):
                break
        except Exception as exc:
            last_error = f"{candidate_model}: {exc}"
            logger.warning(f"Gemini request error on {last_error}")
    if last_error:
        logger.warning(f"All Gemini models failed. Last error: {last_error}")
    return None


def _call_openai_conversation(transcript, api_key, categories=None):
    url = "https://api.openai.com/v1/chat/completions"
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    payload = {
        "model": os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
        "temperature": 0.2,
        "response_format": {"type": "json_object"},
        "messages": [
            {
                "role": "system",
                "content": (
                    "Bạn là chuyên gia AI CSKH Migcool. Đọc TOÀN BỘ hội thoại 2 chiều để phân tích thực tế "
                    "(không nhảy cảm xúc theo tin lẻ; tách bạch Ý định và Cảm xúc). Trả về JSON gồm: "
                    "ticket_title (tiêu đề Ticket ngắn gọn 5-11 từ tiếng Việt tóm tắt vấn đề cốt lõi, không chứa URL hay câu chào), "
                    "predicted_intent ('Khiếu nại' hoặc 'Tư vấn'), sub_intent, "
                    "sentiment ('Tiêu cực', 'Trung tính', 'Tích cực'), sentiment_score (-1..1), "
                    "sentiment_trend ('escalating'|'de-escalating'|'recovered'|'stable'), "
                    "reason (1 câu tiếng Việt ngắn), urgency ('low'|'medium'|'high'|'critical'), "
                    "extracted_order_reference, predicted_category_name, suggested_reply, "
                    "suggested_replies (mảng đúng 3 câu trả lời gợi ý tiếng Việt khác nhau bám sát tin nhắn khách), "
                    "confidence_score."
                ),
            },
            {"role": "user", "content": transcript},
        ],
    }
    resp = requests.post(url, json=payload, headers=headers, timeout=10)
    if resp.ok:
        parsed = json.loads(resp.json()["choices"][0]["message"]["content"])
        parsed["model_name"] = payload["model"]
        parsed["analysis_mode"] = "llm-context"
        return parsed
    return None


def _build_trend_label(trend):
    return {
        "escalating": "Đang căng thẳng",
        "de-escalating": "Đang hạ nhiệt",
        "recovered": "Tiêu cực → Tích cực",
        "stable": "Ổn định",
    }.get(trend, "Ổn định")


def _session_momentum_analysis(session_msgs, all_inbound_text="", categories=None):
    """
    Bộ máy phân tích cảm xúc có quán tính theo phiên hội thoại (Session Emotional Momentum Engine):
    - Gom cụm ngữ cảnh 2 chiều [Khách] & [Nhân viên]
    - Quán tính cảm xúc: đang tiêu cực mà khách nhắn tin trung tính (mã đơn, SĐT, "tới đâu rồi")
      thì VẪN giữ trạng thái tiêu cực cho tới khi nhân viên xử lý và khách xác nhận hài lòng/dịu lại.
    - Tách bạch Ý định (Khiếu nại vs Tư vấn / Tra cứu đơn) khỏi Cảm xúc (Tiêu cực / Trung tính / Tích cực).
    """
    inbound_msgs = [m for m in session_msgs if m.direction == "inbound"]
    if not inbound_msgs:
        return _rule_based_analysis("", categories)

    session_inbound_text = " \n ".join([(m.content or "").strip() for m in inbound_msgs])
    order_ref = _extract_order_ref(session_inbound_text) or _extract_order_ref(all_inbound_text)

    # Duyệt tuần tự toàn bộ phiên hội thoại để tính quán tính cảm xúc
    momentum = 0.0
    peak_neg = 0.0
    agent_replied_after_neg = False
    had_severe_complaint = False
    had_order_tracking = False
    had_consultation = False
    had_profanity_or_strong_emoji = False
    frustration_msg_count = 0
    neg_turn_count = 0
    last_customer_signals = None
    prev_momentum_before_last_turn = 0.0

    # Đếm các tín hiệu trong "lượt nhắn gần nhất của khách" (từ sau tin nhắn cuối của nhân viên)
    last_agent_idx = -1
    for i, m in enumerate(session_msgs):
        if m.direction == "outbound":
            last_agent_idx = i
    current_turn_inbound = [m for m in session_msgs[last_agent_idx + 1:] if m.direction == "inbound"]

    for idx, msg in enumerate(inbound_msgs):
        sig = _score_single_message(msg.content or "")
        last_customer_signals = sig

        if sig["severe_complaints"]:
            had_severe_complaint = True
        if sig["order_tracking"]:
            had_order_tracking = True
        if sig["consultations"]:
            had_consultation = True
        if sig["has_profanity"] or sig["has_strong_neg_emoji"]:
            had_profanity_or_strong_emoji = True
        if sig["frustrations"] or sig["has_mild_anger"] or sig["has_mild_neg_emoji"]:
            frustration_msg_count += 1

        if idx == len(inbound_msgs) - 1:
            prev_momentum_before_last_turn = momentum

        if sig["tone"] == "negative":
            neg_turn_count += 1
            # Kéo điểm về tiêu cực mạnh mẽ
            momentum = max(-1.0, momentum * 0.45 + sig["polarity"])
            if sig["has_profanity"] or sig["has_strong_neg_emoji"]:
                momentum = min(momentum, -0.75)
            peak_neg = min(peak_neg, momentum)

        elif sig["tone"] == "strong_positive":
            if momentum < -0.35:
                # Khách tự hạ nhiệt & gửi lời cảm ơn/hài lòng rõ ràng -> phục hồi tích cực
                momentum = min(1.0, max(0.35, momentum * 0.25 + sig["polarity"]))
            else:
                momentum = min(1.0, momentum * 0.45 + sig["polarity"])

        elif sig["tone"] == "soft_positive":
            if momentum < -0.25:
                # Khách dịu giọng ("ok em", "được rồi") -> hạ nhiệt về trung tính
                momentum = min(0.35, momentum * 0.45 + 0.18)
            else:
                momentum = min(0.5, momentum * 0.70 + 0.12)

        else:
            # TIN NHẮN TRUNG TÍNH (VD: gửi SĐT, mã đơn, hỏi "đơn tới đâu rồi")
            # GIỮ QUÁN TÍNH CẢM XÚC: chỉ suy giảm nhẹ 12%, KHÔNG reset về 0!
            momentum *= 0.88

    # Kiểm tra lượt nhắn hiện tại của khách có đang chỉ hỏi tiến độ đơn không
    current_turn_text = " ".join([(m.content or "") for m in current_turn_inbound])
    current_turn_sig = _score_single_message(current_turn_text) if current_turn_inbound else (last_customer_signals or {})

    # 1. Quyết định CẢM XÚC cuối cùng dựa trên momentum tích lũy của phiên
    if momentum <= -0.25:
        sentiment = "Tiêu cực"
    elif momentum >= 0.25:
        sentiment = "Tích cực"
    else:
        sentiment = "Trung tính"

    # 2. Quyết định Ý ĐỊNH (tách bạch với cảm xúc!)
    # - Khiếu nại: có sự cố hàng hóa/đổi trả/hủy đơn, HOẶC bức xúc gay gắt (chửi bới / icon giận dữ / phàn nàn dồn dập >= 2 tin)
    # - Tư vấn: hỏi sản phẩm HOẶC chỉ hỏi tra cứu tiến độ đơn hàng (dù cảm xúc đang tiêu cực nhẹ do sốt ruột)
    is_pure_order_check_with_mild_impatience = (
        had_order_tracking
        and not had_severe_complaint
        and not had_profanity_or_strong_emoji
        and frustration_msg_count <= 1
    )

    if had_severe_complaint:
        intent = "Khiếu nại"
        sub_intent = "Khiếu nại đơn hàng / sản phẩm"
    elif had_profanity_or_strong_emoji or (frustration_msg_count >= 2 and not is_pure_order_check_with_mild_impatience):
        intent = "Khiếu nại"
        sub_intent = "Khiếu nại dịch vụ / giao chậm"
    elif had_order_tracking:
        intent = "Tư vấn"
        sub_intent = "Tra cứu đơn hàng"
    elif frustration_msg_count == 1 and not had_consultation:
        # Phàn nàn 1 câu về giao chậm (VD: "giao lâu quá shop ơi") -> nếu có hỏi đơn thì Tra cứu, không thì Khiếu nại nhẹ
        if order_ref or "?" in session_inbound_text:
            intent = "Tư vấn"
            sub_intent = "Tra cứu đơn hàng"
        else:
            intent = "Khiếu nại"
            sub_intent = "Phàn nàn giao chậm"
    else:
        intent = "Tư vấn"
        sub_intent = "Phản hồi tích cực" if sentiment == "Tích cực" else "Tư vấn sản phẩm"

    # 3. Xu hướng cảm xúc (Sentiment Trend)
    if peak_neg <= -0.35 and sentiment == "Tích cực":
        trend = "recovered"
    elif peak_neg <= -0.35 and sentiment == "Trung tính":
        trend = "de-escalating"
    elif sentiment == "Tiêu cực" and (
        momentum <= -0.65 or (current_turn_sig.get("tone") == "negative" and momentum < prev_momentum_before_last_turn)
    ):
        trend = "escalating"
    else:
        trend = "stable"

    # 4. Độ khẩn cấp (Urgency) phân tầng thực tế
    if intent == "Khiếu nại" and sentiment == "Tiêu cực" and (had_profanity_or_strong_emoji or momentum <= -0.65 or had_severe_complaint):
        urgency = "critical"
    elif sentiment == "Tiêu cực" or (intent == "Khiếu nại" and sentiment == "Trung tính"):
        urgency = "high"
    elif sentiment == "Tích cực":
        urgency = "low"
    else:
        urgency = "medium"

    # 5. Giải thích ngắn gọn cho nhân viên (Explainable AI)
    order_hint = f" ({order_ref})" if order_ref else ""
    if trend == "recovered":
        reason = f"Khách từng bức xúc nhưng đã dịu lại và hài lòng sau khi được hỗ trợ{order_hint}."
    elif trend == "de-escalating":
        reason = f"Cảm xúc khách đang hạ nhiệt dần sau phản hồi của nhân viên{order_hint}."
    elif intent == "Tư vấn" and sub_intent == "Tra cứu đơn hàng" and sentiment == "Tiêu cực":
        reason = f"Khách đang sốt ruột về tiến độ giao hàng nhưng chủ yếu hỏi thông tin đơn{order_hint}."
    elif intent == "Khiếu nại" and sentiment == "Tiêu cực":
        if last_customer_signals and last_customer_signals.get("tone") == "neutral" and len(inbound_msgs) > 1:
            reason = f"Khách vừa gửi thêm thông tin nhưng tâm lý vẫn đang bức xúc từ các tin trước{order_hint}."
        else:
            reason = f"Khách đang bức xúc / phản ánh sự cố đơn hàng cần ưu tiên xử lý ngay{order_hint}."
    elif intent == "Khiếu nại" and sentiment == "Trung tính":
        reason = f"Khách phản ánh vấn đề đơn hàng/sản phẩm với thái độ bình tĩnh{order_hint}."
    elif sentiment == "Tích cực":
        reason = f"Khách phản hồi tích cực, hài lòng với sản phẩm và dịch vụ của shop."
    elif sub_intent == "Tra cứu đơn hàng":
        reason = f"Khách đang hỏi kiểm tra tiến độ đơn hàng bình thường{order_hint}."
    else:
        reason = "Khách đang trao đổi, hỏi thông tin sản phẩm/dịch vụ với tâm lý bình thường."

    # 6. Gợi ý 3 câu trả lời phù hợp sát ngữ cảnh hiện tại
    if trend == "recovered" or sentiment == "Tích cực":
        suggested_replies = [
            "Dạ Migcool cảm ơn bạn rất nhiều vì đã thông cảm ạ! Bên mình sẽ theo sát để giao sớm nhất cho bạn nhé ❤️",
            "Dạ cảm ơn bạn đã kiên nhẫn chờ shop ạ. Ngay khi shipper xuất phát giao bên mình sẽ nhắn báo bạn liền nhé!",
            "Dạ Migcool rất vui khi được hỗ trợ bạn ạ! Nếu cần thêm thông tin gì bạn cứ nhắn shop bất cứ lúc nào nhé.",
        ]
    elif sub_intent == "Tra cứu đơn hàng" and sentiment == "Tiêu cực":
        if order_ref:
            suggested_replies = [
                f"Dạ Migcool xin lỗi bạn vì để bạn chờ lâu ạ. Mình đang kiểm tra ngay hành trình đơn {order_ref} và báo lại bạn liền nhé!",
                f"Dạ bên mình đã gửi yêu cầu giục ưu tiên giao đơn {order_ref} tới đơn vị vận chuyển rồi ạ, bạn đợi shop ít phút cập nhật nha!",
                f"Dạ thành thật xin lỗi bạn vì sự chậm trễ của đơn {order_ref}. Shop sẽ theo dõi sát đến khi bạn nhận được hàng tận tay ạ.",
            ]
        else:
            suggested_replies = [
                "Dạ Migcool xin lỗi bạn vì đơn giao hơi chậm ạ! Bạn cho shop xin mã đơn hoặc SĐT để mình tra cứu vị trí đơn ngay nhé.",
                "Dạ bên mình rất hiểu bạn đang mong hàng ạ. Bạn nhắn giúp shop SĐT đặt hàng để mình hối bưu cục phát gấp cho bạn liền nha!",
                "Dạ thành thật xin lỗi bạn vì sự bất tiện này. Shop sẽ ưu tiên kiểm tra và cập nhật lịch giao cụ thể cho bạn ngay khi có mã đơn ạ.",
            ]
    elif intent == "Khiếu nại":
        if order_ref:
            suggested_replies = [
                f"Dạ Migcool thành thật xin lỗi bạn vì trải nghiệm chưa tốt với đơn {order_ref}. Bên mình đang ưu tiên xử lý dứt điểm ngay cho bạn ạ!",
                f"Dạ shop đã ghi nhận phản ánh cho đơn {order_ref} và chuyển bộ phận xử lý khẩn cấp, mình sẽ phản hồi phương án hỗ trợ trong ít phút ạ.",
                f"Dạ bạn yên tâm nhé, Migcool cam kết hỗ trợ đổi trả/xử lý thỏa đáng cho đơn {order_ref} để không làm ảnh hưởng quyền lợi của bạn ạ.",
            ]
        else:
            suggested_replies = [
                "Dạ Migcool thành thật xin lỗi bạn vì sự bất tiện này ạ! Bạn cho shop xin mã đơn hoặc SĐT đặt hàng để bên mình xử lý ngay nhé.",
                "Dạ shop rất tiếc khi để bạn có trải nghiệm chưa tốt. Bạn gửi giúp mình ảnh/thông tin đơn để bên mình hỗ trợ đổi trả hoặc xử lý gấp ạ.",
                "Dạ mình đã báo quản lý ưu tiên hỗ trợ trường hợp của bạn ngay, bạn cho shop xin SĐT để nhân viên gọi xác nhận trực tiếp nha!",
            ]
    elif sub_intent == "Tra cứu đơn hàng":
        if order_ref:
            suggested_replies = [
                f"Dạ để Migcool kiểm tra ngay tiến độ giao đơn {order_ref} cho bạn nhé! Bạn đợi shop một chút ạ.",
                f"Dạ đơn {order_ref} đang được hệ thống kiểm tra hành trình vận chuyển, mình sẽ gửi lại thời gian dự kiến giao cho bạn liền ạ!",
                f"Dạ ngoài đơn {order_ref} ra bạn có cần thay đổi SĐT hay khung giờ nhận hàng không để shop ghi chú cho shipper luôn ạ?",
            ]
        else:
            suggested_replies = [
                "Dạ bạn vui lòng gửi giúp shop mã đơn hàng hoặc SĐT đặt hàng để bên mình kiểm tra tiến độ giao ngay ạ!",
                "Dạ bạn cho shop xin tên người nhận hoặc SĐT đặt hàng để mình tra cứu hành trình đơn cho bạn trong 1 phút nhé!",
                "Dạ nếu bạn cần giao gấp trong khung giờ cụ thể, cứ nhắn kèm SĐT để shop note ưu tiên cho bên vận chuyển luôn ạ.",
            ]
    else:
        suggested_replies = [
            "Dạ Migcool xin chào bạn! Shop có thể hỗ trợ tư vấn mẫu mã, size hoặc thông tin sản phẩm nào cho bạn hôm nay ạ?",
            "Dạ mẫu này bên mình đang có sẵn hàng ạ! Bạn cho shop xin chiều cao, cân nặng để mình tư vấn size mặc đẹp nhất nhé.",
            "Dạ bạn muốn xem thêm ảnh thật sản phẩm hay báo giá ưu đãi hiện tại để shop gửi chi tiết cho bạn tham khảo ạ?",
        ]
    suggested = suggested_replies[0]

    confidence = 0.94 if (abs(momentum) >= 0.45 or had_severe_complaint) else 0.88
    rule_title = build_rule_ticket_title(
        session_msgs=session_msgs,
        intent=intent,
        sub_intent=sub_intent,
        order_ref=order_ref,
    )

    return {
        "model_name": "migcool-hybrid-momentum",
        "analysis_mode": "rule-momentum",
        "engine_version": ENGINE_VERSION,
        "ticket_title": rule_title,
        "predicted_intent": intent,
        "sub_intent": sub_intent,
        "sentiment": sentiment,
        "sentiment_score": round(momentum, 2),
        "sentiment_trend": trend,
        "sentiment_trend_label": _build_trend_label(trend),
        "reason": reason,
        "urgency": urgency,
        "extracted_order_reference": order_ref,
        "predicted_category_name": "Order Support",
        "suggested_reply": suggested,
        "suggested_replies": suggested_replies,
        "confidence_score": confidence,
        "session_message_count": len(session_msgs),
    }


def analyze_customer_message(content, categories=None):
    """
    Phân tích 1 tin nhắn đơn lẻ (dùng cho test độc lập hoặc fallback khi không có đối tượng Conversation).
    """
    if not content or not isinstance(content, str):
        content = ""

    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    if gemini_key:
        try:
            result = _call_gemini_conversation(f"[Khách]: {content}", gemini_key, categories)
            if result:
                result["sentiment_trend_label"] = _build_trend_label(result.get("sentiment_trend"))
                return _normalize_analysis_result(result, content)
        except Exception as e:
            logger.warning(f"Gọi Gemini API thất bại, chuyển sang fallback: {e}")

    openai_key = os.getenv("OPENAI_API_KEY", "").strip()
    if openai_key:
        try:
            result = _call_openai_conversation(f"[Khách]: {content}", openai_key, categories)
            if result:
                result["sentiment_trend_label"] = _build_trend_label(result.get("sentiment_trend"))
                return _normalize_analysis_result(result, content)
        except Exception as e:
            logger.warning(f"Gọi OpenAI API thất bại, chuyển sang fallback: {e}")

    return _rule_based_analysis(content, categories)


def _rule_based_analysis(content, categories=None):
    """Phân tích fallback cho 1 tin nhắn đơn lẻ."""
    text = (content or "").strip()
    sig = _score_single_message(text)
    order_ref = _extract_order_ref(text)

    if sig["tone"] == "negative":
        sentiment = "Tiêu cực"
    elif sig["tone"] == "strong_positive":
        sentiment = "Tích cực"
    else:
        sentiment = "Trung tính"

    if sig["severe_complaints"] or sig["has_profanity"] or sig["has_strong_neg_emoji"]:
        intent = "Khiếu nại"
        sub_intent = "Khiếu nại đơn hàng / dịch vụ"
    elif sig["order_tracking"]:
        intent = "Tư vấn"
        sub_intent = "Tra cứu đơn hàng"
    elif sig["frustrations"] and not sig["consultations"]:
        intent = "Khiếu nại"
        sub_intent = "Phàn nàn giao chậm"
    else:
        intent = "Tư vấn"
        sub_intent = "Tư vấn sản phẩm"

    if intent == "Khiếu nại" and sentiment == "Tiêu cực":
        urgency = "critical" if (sig["has_profanity"] or sig["has_strong_neg_emoji"] or sig["severe_complaints"]) else "high"
    elif sentiment == "Tiêu cực":
        urgency = "high"
    elif sentiment == "Tích cực":
        urgency = "low"
    else:
        urgency = "medium"

    return {
        "model_name": "migcool-hybrid-momentum",
        "analysis_mode": "rule-single",
        "engine_version": ENGINE_VERSION,
        "predicted_intent": intent,
        "sub_intent": sub_intent,
        "sentiment": sentiment,
        "sentiment_score": round(sig["polarity"], 2),
        "sentiment_trend": "stable",
        "sentiment_trend_label": "Ổn định",
        "reason": "Phân tích dựa trên nội dung tin nhắn khách gửi.",
        "urgency": urgency,
        "extracted_order_reference": order_ref,
        "predicted_category_name": "Order Support",
        "suggested_reply": "Dạ Migcool xin chào bạn! Shop có thể hỗ trợ gì cho bạn hôm nay ạ?",
        "confidence_score": 0.90,
    }


def has_llm_api_key():
    return bool(os.getenv("GEMINI_API_KEY", "").strip() or os.getenv("OPENAI_API_KEY", "").strip())


def analyze_conversation_fast(conversation, categories=None):
    """
    Phân tích tức thì (<1ms, không gọi mạng) dùng Bộ máy Quán tính cảm xúc theo phiên.
    Dùng để trả kết quả ngay lập tức khi nhận tin nhắn mà không gây nghẽn hay khóa SQLite.
    """
    if not conversation:
        return _rule_based_analysis("", categories)

    inbound_messages = list(
        conversation.messages.filter(direction="inbound").order_by("-created_at", "-id")[:20]
    )
    inbound_messages.reverse()
    if not inbound_messages:
        return _rule_based_analysis("", categories)

    session_msgs = _extract_active_session(inbound_messages)
    inbound_msgs = session_msgs
    if not inbound_msgs:
        return _rule_based_analysis("", categories)

    all_inbound_text = " \n ".join([(m.content or "") for m in inbound_messages])
    result = _session_momentum_analysis(session_msgs, all_inbound_text=all_inbound_text, categories=categories)
    result["llm_attempted"] = False
    return result


def analyze_conversation_context(conversation, categories=None, preloaded_messages=None):
    """
    HYBRID CONVERSATION CONTEXT ENGINE:
    1. Tách phiên hội thoại hiện tại (cắt phiên nếu giãn cách > 4 giờ).
    2. Nếu có GEMINI_API_KEY hoặc OPENAI_API_KEY: gửi toàn bộ mạch chat 2 chiều [Khách]/[Nhân viên]
       cho LLM đọc hiểu ngữ cảnh tự nhiên, tách bạch Ý định & Cảm xúc, trả kèm lý do ngắn gọn.
    3. Fallback tức thì sang Bộ máy Quán tính Cảm xúc theo Phiên (_session_momentum_analysis)
       khi không có key hoặc gọi API lỗi.
    """
    if not conversation and preloaded_messages is None:
        return _rule_based_analysis("", categories)

    if preloaded_messages is not None:
        inbound_messages = [m for m in preloaded_messages if getattr(m, "direction", "inbound") == "inbound"]
    else:
        inbound_messages = list(
            conversation.messages.filter(direction="inbound").order_by("-created_at", "-id")[:20]
        )
        inbound_messages.reverse()

    if not inbound_messages:
        return _rule_based_analysis("", categories)

    session_msgs = _extract_active_session(inbound_messages)
    if not session_msgs:
        return _rule_based_analysis("", categories)

    all_inbound_text = " \n ".join([(m.content or "") for m in inbound_messages])
    transcript = _format_transcript_for_llm(session_msgs)

    # 1. Thử LLM Context Mode (Gemini)
    llm_attempted = False
    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    if gemini_key and transcript:
        llm_attempted = True
        try:
            result = _call_gemini_conversation(transcript, gemini_key, categories)
            if result:
                result["sentiment_trend_label"] = _build_trend_label(result.get("sentiment_trend"))
                result["session_message_count"] = len(session_msgs)
                result["llm_attempted"] = True
                return _normalize_analysis_result(result, all_inbound_text)
        except Exception as e:
            logger.warning(f"Gemini context analysis failed, falling back to momentum engine: {e}")

    # 2. Thử LLM Context Mode (OpenAI)
    openai_key = os.getenv("OPENAI_API_KEY", "").strip()
    if openai_key and transcript:
        llm_attempted = True
        try:
            result = _call_openai_conversation(transcript, openai_key, categories)
            if result:
                result["sentiment_trend_label"] = _build_trend_label(result.get("sentiment_trend"))
                result["session_message_count"] = len(session_msgs)
                result["llm_attempted"] = True
                return _normalize_analysis_result(result, all_inbound_text)
        except Exception as e:
            logger.warning(f"OpenAI context analysis failed, falling back to momentum engine: {e}")

    # 3. Fallback: Session Emotional Momentum Engine
    fallback = _session_momentum_analysis(session_msgs, all_inbound_text=all_inbound_text, categories=categories)
    fallback["llm_attempted"] = llm_attempted
    return fallback


def _run_background_ai_worker(conversation_id, initial_delay=0.35):
    """Worker chạy nền gọi Gemini AI mà KHÔNG khóa SQLite hay làm lag việc gửi/nhận tin nhắn."""
    from django.db import connections
    from tickets.models import Category, Conversation, TicketAIAnalysis

    delay = initial_delay
    try:
        while True:
            if delay > 0:
                time.sleep(delay)
            delay = 0.35

            try:
                conversation = (
                    Conversation.objects.select_related("ticket", "ticket__category")
                    .filter(id=conversation_id)
                    .first()
                )
                if not conversation or not conversation.ticket:
                    break

                ticket = conversation.ticket
                recent_msgs = list(
                    conversation.messages.filter(direction="inbound").order_by("-created_at", "-id")[:20]
                )
                if not recent_msgs:
                    break
                latest_msg = recent_msgs[0]
                recent_msgs.reverse()

                all_cats = list(Category.objects.all())
                # Đóng hoàn toàn kết nối DB trước khi gọi HTTP ra Gemini (KHÔNG giữ lock SQLite)
                connections.close_all()

                ai_data = analyze_conversation_context(
                    conversation,
                    categories=all_cats,
                    preloaded_messages=recent_msgs,
                )
                if ai_data and isinstance(ai_data, dict):
                    urgency = str(ai_data.get("urgency") or "medium").lower()
                    update_fields = []
                    if urgency in ["critical", "high", "medium", "low"] and ticket.priority != urgency:
                        ticket.priority = urgency
                        update_fields.append("priority")

                    extracted_order = str(ai_data.get("extracted_order_reference") or "").strip()
                    if extracted_order and not ticket.order_reference:
                        ticket.order_reference = extracted_order[:100]
                        update_fields.append("order_reference")

                    proposed_title = str(ai_data.get("ticket_title") or "").strip()
                    if proposed_title and should_auto_update_ticket_title(ticket, proposed_title):
                        clean_title = _truncate_smart(proposed_title, max_len=72)
                        ticket.title = clean_title
                        update_fields.append("title")
                        ai_data["applied_ticket_title"] = clean_title

                    cat_obj = ticket.category
                    cat_name = ai_data.get("predicted_category_name")
                    if cat_name:
                        matched_cat = Category.objects.filter(name__icontains=cat_name).first()
                        if matched_cat:
                            cat_obj = matched_cat
                            if ticket.category_id != matched_cat.id:
                                ticket.category = matched_cat
                                update_fields.append("category")

                    if update_fields:
                        ticket.save(update_fields=update_fields)

                    TicketAIAnalysis.objects.create(
                        ticket=ticket,
                        source_message=latest_msg,
                        model_name=str(ai_data.get("model_name") or "migcool-ai"),
                        predicted_category=cat_obj,
                        predicted_intent=str(ai_data.get("predicted_intent") or "Tư vấn"),
                        sentiment=str(ai_data.get("sentiment") or "Trung tính"),
                        urgency=urgency,
                        extracted_order_reference=extracted_order,
                        suggested_reply=str(ai_data.get("suggested_reply") or ""),
                        confidence_score=ai_data.get("confidence_score") or 0.92,
                        needs_human_review=True,
                        review_status=TicketAIAnalysis.REVIEW_PENDING,
                        raw_result=ai_data,
                    )
            except Exception as exc:
                logger.warning(f"Background AI refresh error for conversation {conversation_id}: {exc}")
            finally:
                connections.close_all()

            with _ai_refresh_lock:
                if conversation_id in _ai_pending_rerun:
                    _ai_pending_rerun.discard(conversation_id)
                    continue
                _ai_active_convos.discard(conversation_id)
                break
    except Exception:
        with _ai_refresh_lock:
            _ai_active_convos.discard(conversation_id)
            _ai_pending_rerun.discard(conversation_id)
        connections.close_all()


def schedule_conversation_ai_refresh(conversation_id, delay=0.35):
    """
    Lên lịch phân tích AI ở tiến trình nền (non-blocking).
    Nếu đang có luồng AI chạy cho hội thoại này, tự động gom cụm và chạy lại 1 lần sau khi xong.
    """
    if not conversation_id:
        return
    with _ai_refresh_lock:
        if conversation_id in _ai_active_convos:
            _ai_pending_rerun.add(conversation_id)
            return
        _ai_active_convos.add(conversation_id)

    worker = threading.Thread(
        target=_run_background_ai_worker,
        args=(conversation_id, delay),
        daemon=True,
        name=f"migcool-ai-{conversation_id}",
    )
    worker.start()
