import os
import sys
import time
import requests
from django.core.management.base import BaseCommand
from django.utils import timezone
from tickets.services.inbound import process_inbound_message


class Command(BaseCommand):
    help = "Chạy tiến trình lắng nghe tin nhắn trực tiếp từ Telegram Bot (@migcool_bot)"

    def handle(self, *args, **options):
        bot_token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
        bot_username = os.getenv("TELEGRAM_BOT_USERNAME", "@migcool_bot")

        if not bot_token:
            self.stderr.write(
                self.style.ERROR("Thiếu TELEGRAM_BOT_TOKEN trong file .env! Không thể khởi chạy Telegram Bot.")
            )
            return

        self.stdout.write(
            self.style.SUCCESS("Đang kết nối đến Telegram Bot API...")
        )

        # 1. Kiểm tra thông tin Bot
        try:
            me_resp = requests.get(
                f"https://api.telegram.org/bot{bot_token}/getMe",
                timeout=15,
            )
            me_data = me_resp.json()
            if not me_resp.ok or not me_data.get("ok"):
                self.stderr.write(
                    self.style.ERROR(f"Không thể xác thực Bot: {me_data.get('description')}")
                )
                return
            bot_info = me_data["result"]
            bot_username = f"@{bot_info.get('username')}"
        except Exception as e:
            self.stderr.write(
                self.style.ERROR(f"Lỗi kết nối mạng đến Telegram: {e}")
            )
            return

        # 2. Xóa Webhook cũ để kích hoạt polling
        try:
            del_resp = requests.post(
                f"https://api.telegram.org/bot{bot_token}/deleteWebhook",
                json={"drop_pending_updates": False},
                timeout=15,
            )
            del_data = del_resp.json()
            if del_data.get("ok"):
                self.stdout.write(
                    self.style.SUCCESS("Đã gỡ Webhook cũ thành công, sẵn sàng nhận tin trực tiếp.")
                )
        except Exception as e:
            self.stdout.write(f"Cảnh báo khi gỡ webhook: {e}")

        self.stdout.write("=" * 65)
        self.stdout.write(
            self.style.SUCCESS(
                f"🚀 MIGCOOL TELEGRAM BOT ĐANG HOẠT ĐỘNG TRỰC TUYẾN!\n"
                f"   • Tên Bot: {bot_info.get('first_name')} ({bot_username})\n"
                f"   • Hỗ trợ: Văn bản, Hình ảnh, Nhãn dán (Sticker), Media, Âm thanh\n"
                f"   • Trạng thái: Đang lắng nghe tin nhắn liên tục (Long-polling)...\n"
                f"   • (Nhấn Ctrl + C để tạm dừng)"
            )
        )
        self.stdout.write("=" * 65)

        offset = 0

        while True:
            try:
                # Long polling với timeout 20 giây
                url = f"https://api.telegram.org/bot{bot_token}/getUpdates"
                params = {"offset": offset, "timeout": 20}
                response = requests.get(url, params=params, timeout=25)

                if not response.ok:
                    self.stderr.write(
                        self.style.ERROR(f"HTTP Error {response.status_code} từ Telegram: {response.text}")
                    )
                    time.sleep(2)
                    continue

                data = response.json()
                if not data.get("ok"):
                    self.stderr.write(
                        self.style.ERROR(f"Telegram API báo lỗi: {data.get('description')}")
                    )
                    time.sleep(2)
                    continue

                updates = data.get("result", [])
                for u in updates:
                    offset = max(offset, u["update_id"] + 1)
                    msg = u.get("message") or u.get("edited_message")
                    if not msg:
                        continue

                    # 3. Phân loại nội dung tin nhắn đa dạng: Text, Ảnh, Nhãn dán, v.v.
                    text = msg.get("text") or ""
                    caption = msg.get("caption") or ""
                    content_to_save = ""

                    if msg.get("photo"):
                        photos = msg.get("photo", [])
                        photo_url = ""
                        if photos:
                            file_id = photos[-1].get("file_id")
                            try:
                                f_res = requests.get(
                                    f"https://api.telegram.org/bot{bot_token}/getFile?file_id={file_id}",
                                    timeout=6,
                                )
                                if f_res.ok and f_res.json().get("ok"):
                                    f_path = f_res.json()["result"]["file_path"]
                                    photo_url = f"https://api.telegram.org/file/bot{bot_token}/{f_path}"
                            except Exception:
                                pass

                        if photo_url:
                            content_to_save = f"[Hình ảnh: {photo_url}] {caption}".strip()
                        else:
                            content_to_save = f"[Hình ảnh] {caption}".strip() or "[Hình ảnh]"

                    elif msg.get("sticker"):
                        sticker_data = msg.get("sticker", {})
                        emoji = sticker_data.get("emoji", "")
                        file_id = (
                            sticker_data.get("thumbnail", {}).get("file_id")
                            or sticker_data.get("file_id")
                        )
                        sticker_url = ""
                        if file_id:
                            try:
                                f_res = requests.get(
                                    f"https://api.telegram.org/bot{bot_token}/getFile?file_id={file_id}",
                                    timeout=5,
                                )
                                if f_res.ok and f_res.json().get("ok"):
                                    f_path = f_res.json()["result"]["file_path"]
                                    sticker_url = f"https://api.telegram.org/file/bot{bot_token}/{f_path}"
                            except Exception:
                                pass

                        if sticker_url:
                            content_to_save = f"[Nhãn dán: {sticker_url}] {emoji}".strip()
                        else:
                            content_to_save = f"[Nhãn dán {emoji}]" if emoji else "[Nhãn dán / Sticker]"

                    elif msg.get("animation"):
                        content_to_save = f"[Ảnh động/GIF] {caption}".strip() or "[Ảnh động/GIF]"

                    elif msg.get("voice") or msg.get("audio"):
                        content_to_save = f"[Tin nhắn thoại] {caption}".strip() or "[Tin nhắn thoại]"

                    elif msg.get("video") or msg.get("video_note"):
                        content_to_save = f"[Video clip] {caption}".strip() or "[Video clip]"

                    elif msg.get("document"):
                        doc_name = msg.get("document", {}).get("file_name", "Tệp đính kèm")
                        content_to_save = f"[Tài liệu: {doc_name}] {caption}".strip()

                    elif text:
                        content_to_save = text

                    else:
                        content_to_save = "[Tin nhắn đa phương tiện]"

                    chat = msg.get("chat", {})
                    sender = msg.get("from", {})
                    chat_id = str(chat.get("id"))
                    sender_id = str(sender.get("id"))
                    message_id = str(msg.get("message_id"))

                    full_name = f"{sender.get('first_name', '')} {sender.get('last_name', '')}".strip()
                    display_name = full_name or sender.get("username") or f"Telegram User {sender_id}"

                    time_str = timezone.now().strftime("%H:%M:%S")
                    self.stdout.write(
                        self.style.WARNING(
                            f"\n📩 [{time_str}] Tin nhắn mới từ: {display_name} (Chat ID: {chat_id})\n"
                            f"   Nội dung: \"{content_to_save}\""
                        )
                    )

                    # Xử lý đồng bộ vào hệ thống Migcool
                    try:
                        result = process_inbound_message(
                            platform="telegram",
                            external_account_id=bot_username,
                            external_conversation_id=chat_id,
                            external_customer_id=sender_id,
                            external_message_id=message_id,
                            content=content_to_save,
                            display_name=display_name,
                        )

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
                        self.stderr.write(
                            self.style.ERROR(f"   ❌ Lỗi xử lý tin nhắn: {err}")
                        )

            except requests.Timeout:
                # Timeout bình thường của long polling
                continue
            except requests.RequestException as net_err:
                self.stderr.write(self.style.ERROR(f"Mất kết nối Telegram: {net_err}"))
                time.sleep(2)
            except KeyboardInterrupt:
                self.stdout.write(self.style.SUCCESS("\n🛑 Đã dừng tiến trình Telegram Bot."))
                break
            except Exception as e:
                self.stderr.write(self.style.ERROR(f"Lỗi: {e}"))
                time.sleep(2)
