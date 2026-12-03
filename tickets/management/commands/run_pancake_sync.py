import time

from django.core.management.base import BaseCommand
from django.utils import timezone

from tickets.models import TicketMessage
from tickets.services.inbound import process_inbound_message
from tickets.services.pancake import (
    _extract_pancake_attachments,
    _extract_rich_message,
    _strip_html,
    detect_platform_from_pancake_page,
    fetch_pancake_conversation_messages,
    fetch_pancake_conversations,
    get_pancake_shopee_config,
)


class Command(BaseCommand):
    help = "Chạy tiến trình đồng bộ tin nhắn Shopee trực tiếp từ Pancake Public API (không cần gói Webhook)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--interval",
            type=float,
            default=3.0,
            help="Chu kỳ kiểm tra tin mới (giây, mặc định 3 giây).",
        )
        parser.add_argument(
            "--days",
            type=int,
            default=3,
            help="Số ngày hội thoại gần nhất cần theo dõi (mặc định 3 ngày).",
        )

    def _is_shop_message(self, msg, page_id, raw_shop_num):
        if msg.get("is_from_page") is True or msg.get("from_page") is True:
            return True
        if msg.get("admin_id") or msg.get("from_admin"):
            return True

        sender = msg.get("from") if isinstance(msg.get("from"), dict) else {}
        if sender.get("admin_id"):
            return True

        sender_id = str(sender.get("id") or msg.get("sender_id") or msg.get("from_id") or "").strip()
        # Lưu ý: trên Pancake Shopee, Page/Shop có tiền tố 'spo_' (trùng page_id),
        # còn Khách mua hàng có tiền tố 'sp_' -> KHÔNG được lọc nhầm 'sp_'!
        if sender_id and (
            sender_id == page_id
            or sender_id == raw_shop_num
            or sender_id.lower().startswith("spo_")
        ):
            return True
        return False

    def _extract_customer_info(self, convo, page_id):
        customers = convo.get("customers") or []
        first_cust = customers[0] if isinstance(customers, list) and customers and isinstance(customers[0], dict) else {}
        c_from = convo.get("from") if isinstance(convo.get("from"), dict) else {}

        pancake_customer_id = str(first_cust.get("id") or convo.get("customer_id") or "").strip()
        ext_customer_id = str(
            first_cust.get("fb_id")
            or c_from.get("id")
            or first_cust.get("id")
            or convo.get("customer_id")
            or convo.get("id")
            or ""
        ).strip()
        display_name = str(
            first_cust.get("name")
            or c_from.get("name")
            or convo.get("from_name")
            or ""
        ).strip()

        if not display_name:
            platform = detect_platform_from_pancake_page(page_id)
            display_name = f"{platform.capitalize()} User {ext_customer_id}"

        return pancake_customer_id, ext_customer_id, display_name

    def handle(self, *args, **options):
        page_id, token = get_pancake_shopee_config()
        interval = max(1.5, float(options.get("interval") or 3.0))
        lookback_days = max(1, int(options.get("days") or 3))

        if not page_id or not token:
            self.stderr.write(
                self.style.ERROR("Thiếu PANCAKE_SHOPEE_PAGE_ID hoặc PANCAKE_SHOPEE_ACCESS_TOKEN trong .env!")
            )
            return

        platform = detect_platform_from_pancake_page(page_id)
        raw_shop_num = page_id.split("_", 1)[1] if "_" in page_id else page_id

        self.stdout.write(self.style.SUCCESS(f"Đang kết nối Pancake Public API cho trang {page_id} ({platform})..."))

        try:
            init_convos = fetch_pancake_conversations(
                page_id=page_id,
                access_token=token,
                since_ts=int(time.time()) - lookback_days * 86400,
                until_ts=int(time.time()) + 300,
                page_size=20,
            )
        except Exception as exc:
            self.stderr.write(self.style.ERROR(f"Không thể kết nối Pancake Public API: {exc}"))
            return

        self.stdout.write("=" * 65)
        self.stdout.write(
            self.style.SUCCESS(
                f"🚀 MIGCOOL SHOPEE SYNC (QUA PANCAKE API) ĐANG CHẠY TRỰC TUYẾN!\n"
                f"   • Trang Shopee: {page_id} (nền tảng: {platform})\n"
                f"   • Hội thoại hiện có ({lookback_days} ngày qua): {len(init_convos)}\n"
                f"   • Chế độ: Tự động đồng bộ mỗi {interval:.0f} giây (Không cần gói Webhook)\n"
                f"   • (Nhấn Ctrl + C để tạm dừng)"
            )
        )
        self.stdout.write("=" * 65)

        seen_convo_sig = {}
        existing_msg_ids = set(
            TicketMessage.objects.filter(
                conversation__platform=platform,
            )
            .exclude(external_message_id="")
            .values_list("external_message_id", flat=True)
        )

        while True:
            try:
                now_ts = int(time.time())
                convos = fetch_pancake_conversations(
                    page_id=page_id,
                    access_token=token,
                    since_ts=now_ts - lookback_days * 86400,
                    until_ts=now_ts + 300,
                    page_size=20,
                )

                for convo in convos:
                    if not isinstance(convo, dict):
                        continue
                    convo_id = str(convo.get("id") or "").strip()
                    if not convo_id:
                        continue

                    sig = (
                        str(convo.get("updated_at") or ""),
                        str(convo.get("snippet") or ""),
                        str(convo.get("last_message_id") or ""),
                        str(convo.get("message_count") or ""),
                    )
                    if seen_convo_sig.get(convo_id) == sig:
                        continue

                    pancake_cust_id, ext_cust_id, display_name = self._extract_customer_info(convo, page_id)

                    try:
                        messages = fetch_pancake_conversation_messages(
                            conversation_id=convo_id,
                            customer_id=pancake_cust_id,
                            page_id=page_id,
                            access_token=token,
                        )
                    except Exception as msg_err:
                        self.stderr.write(
                            self.style.WARNING(f"⚠️ Không đọc được tin nhắn hội thoại {convo_id}: {msg_err}")
                        )
                        continue

                    # Sắp xếp tin nhắn cũ -> mới
                    messages_sorted = sorted(
                        [m for m in messages if isinstance(m, dict)],
                        key=lambda m: str(m.get("inserted_at") or m.get("created_at") or ""),
                    )

                    for msg in messages_sorted:
                        if self._is_shop_message(msg, page_id, raw_shop_num):
                            continue

                        msg_id = str(msg.get("id") or msg.get("message_id") or "").strip()
                        if not msg_id:
                            ts_key = msg.get("inserted_at") or msg.get("created_at") or int(time.time())
                            msg_id = f"pk_{convo_id}_{ts_key}"

                        if msg_id in existing_msg_ids:
                            continue

                        raw_text = (
                            msg.get("original_message")
                            or (msg.get("message") if isinstance(msg.get("message"), str) else "")
                            or msg.get("text")
                            or ""
                        )
                        text = _strip_html(raw_text)
                        att_parts, msg_type = _extract_pancake_attachments(msg.get("attachments"))
                        rich_text, rich_type = _extract_rich_message(msg.get("rich_message"))

                        parts = list(att_parts)
                        if rich_text:
                            parts.append(rich_text)
                            if msg_type == "text":
                                msg_type = rich_type
                        if text:
                            parts.append(text)
                        content = " ".join(parts).strip()
                        if not content:
                            continue

                        sender = msg.get("from") if isinstance(msg.get("from"), dict) else {}
                        sender_name = str(sender.get("name") or display_name).strip()
                        sender_id = str(sender.get("id") or ext_cust_id).strip()

                        time_str = timezone.now().strftime("%H:%M:%S")
                        self.stdout.write(
                            self.style.WARNING(
                                f"\n🛒 [{time_str}] Tin nhắn Shopee mới từ: {sender_name} (Convo: {convo_id})\n"
                                f"   Nội dung: \"{content}\""
                            )
                        )

                        try:
                            result = process_inbound_message(
                                platform=platform,
                                external_account_id=page_id,
                                external_conversation_id=convo_id,
                                external_customer_id=sender_id,
                                external_message_id=msg_id,
                                content=content,
                                display_name=sender_name,
                                message_type=msg_type,
                            )
                            existing_msg_ids.add(msg_id)
                            if result.get("duplicate"):
                                self.stdout.write("   ⚠️ Tin nhắn đã tồn tại (bỏ qua).")
                            else:
                                ticket = result.get("ticket")
                                ai = result.get("ai_analysis")
                                self.stdout.write(
                                    self.style.SUCCESS(
                                        f"   ✅ Đã đồng bộ vào Ticket #{ticket.id if ticket else 'N/A'}\n"
                                        f"   🤖 AI Phân tích: Ý định='{ai.predicted_intent if ai else 'Chung'}' "
                                        f"| Cảm xúc='{ai.sentiment if ai else 'neutral'}'"
                                    )
                                )
                        except Exception as err:
                            self.stderr.write(self.style.ERROR(f"   ❌ Lỗi đồng bộ tin Shopee: {err}"))

                    seen_convo_sig[convo_id] = sig

                time.sleep(interval)

            except KeyboardInterrupt:
                self.stdout.write(self.style.SUCCESS("\n🛑 Đã dừng tiến trình đồng bộ Shopee (Pancake)."))
                break
            except Exception as exc:
                self.stderr.write(self.style.ERROR(f"Lỗi đồng bộ Pancake: {exc}"))
                time.sleep(max(interval, 5.0))
