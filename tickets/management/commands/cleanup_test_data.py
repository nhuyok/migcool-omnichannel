from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction

from tickets.models import ChannelIdentity, Conversation, Customer, Ticket, TicketAIAnalysis
from tickets.services.ai import ENGINE_VERSION, analyze_conversation_fast

SEED_IT_TITLES = {
    "VPN access unavailable",
    "CRM login issue",
    "Laptop overheating",
    "Shared folder permissions",
    "Monitor not turning on",
    "New employee onboarding access",
    "Wi-Fi instability on 3rd floor",
    "Air conditioning maintenance request",
}

TEST_CUSTOMER_NAMES = {
    "khach hang thu nghiem",
    "khach hang test ai",
    "khach hang test",
    "khách hàng thử nghiệm",
    "khách kiểm tra trạng thái",
    "facebook user 39305157985795930",
}

DUMMY_TEMPLATE_EMAILS = {
    "bruce.wayne@example.com",
    "peter.parker@example.com",
    "sung.jinwoo@example.com",
    "harry.potter@example.com",
    "john.smith@example.com",
    "jane.doe@example.com",
    "michael.brown@example.com",
    "emily.johnson@example.com",
    "lucas.silva@example.com",
    "ana.costa@example.com",
}


class Command(BaseCommand):
    help = "Xóa sạch dữ liệu test mẫu cũ mà KHÔNG ảnh hưởng tới khách hàng & hội thoại thật (Facebook/Telegram/Instagram/Shopee)."

    def handle(self, *args, **options):
        User = get_user_model()
        deleted_tickets = 0
        deleted_convos = 0
        deleted_customers = 0
        deleted_users = 0

        with transaction.atomic():
            # 1. Xóa các Ticket IT tiếng Anh mẫu không có hội thoại
            it_tickets = Ticket.objects.filter(
                title__in=SEED_IT_TITLES,
                conversations__isnull=True,
            )
            c_it = it_tickets.count()
            it_tickets.delete()
            deleted_tickets += c_it

            # 2. Xóa các hội thoại test giả (migcool_test_page / bot_migcool_id / fb_test_ / fb_conv_ / khách test)
            test_ticket_ids = set()
            for convo in Conversation.objects.select_related("ticket", "ticket__customer", "channel_identity").all():
                acc = (convo.external_account_id or "").strip().lower()
                cid = (convo.external_conversation_id or "").strip().lower()
                cust_name = (
                    (convo.ticket.customer.name if (convo.ticket and convo.ticket.customer) else "")
                    or (convo.channel_identity.display_name if convo.channel_identity else "")
                ).strip().lower()

                is_fake_test = (
                    acc in ("migcool_test_page", "bot_migcool_id")
                    or cid.startswith(("fb_test_", "fb_conv_"))
                    or cust_name in TEST_CUSTOMER_NAMES
                )
                if is_fake_test:
                    if convo.ticket_id:
                        test_ticket_ids.add(convo.ticket_id)
                    convo.delete()
                    deleted_convos += 1

            if test_ticket_ids:
                qs_t = Ticket.objects.filter(id__in=test_ticket_ids)
                deleted_tickets += qs_t.count()
                qs_t.delete()

            # 3. Xóa các ChannelIdentity & Customer test (chỉ xóa nếu không còn Ticket/Conversation thật nào gắn vào)
            ChannelIdentity.objects.filter(
                external_account_id__in=["migcool_test_page", "bot_migcool_id"]
            ).delete()

            for cust in Customer.objects.all():
                low_name = (cust.name or "").strip().lower()
                has_real_ticket = cust.tickets.exists()
                has_real_convo = Conversation.objects.filter(channel_identity__customer=cust).exists()
                if not has_real_ticket and not has_real_convo:
                    cust.channel_identities.all().delete()
                    cust.delete()
                    deleted_customers += 1
                elif low_name in TEST_CUSTOMER_NAMES and not has_real_ticket:
                    cust.channel_identities.all().delete()
                    cust.delete()
                    deleted_customers += 1

            # 4. Dọn user mẫu @example.com (chuyển quyền sở hữu ticket nếu có sang admin chính trước khi xóa)
            primary_admin = (
                User.objects.filter(username="huyhoang").first()
                or User.objects.filter(is_superuser=True).order_by("id").first()
            )
            dummy_users = User.objects.filter(email__in=DUMMY_TEMPLATE_EMAILS)
            if primary_admin and dummy_users.exists():
                Ticket.objects.filter(created_by__in=dummy_users).update(created_by=primary_admin)
                Ticket.objects.filter(assigned_to__in=dummy_users).update(assigned_to=None)
                deleted_users = dummy_users.count()
                dummy_users.delete()

            # 5. Đảm bảo AI sentiment các hội thoại thật được đánh giá lại CHỈ từ tin nhắn khách hàng
            for convo in Conversation.objects.select_related("ticket").all():
                if not convo.ticket:
                    continue
                latest_in = convo.messages.filter(direction="inbound").order_by("-id").first()
                if not latest_in:
                    continue
                latest_ai = TicketAIAnalysis.objects.filter(ticket=convo.ticket).order_by("-id").first()
                raw = latest_ai.raw_result if (latest_ai and isinstance(latest_ai.raw_result, dict)) else {}
                if raw.get("engine_version") != ENGINE_VERSION:
                    ai_data = analyze_conversation_fast(convo)
                    if ai_data:
                        TicketAIAnalysis.objects.create(
                            ticket=convo.ticket,
                            source_message=latest_in,
                            model_name=str(ai_data.get("model_name") or "migcool-ai"),
                            predicted_category=convo.ticket.category,
                            predicted_intent=str(ai_data.get("predicted_intent") or "Tư vấn"),
                            sentiment=str(ai_data.get("sentiment") or "Trung tính"),
                            urgency=str(ai_data.get("urgency") or "medium").lower(),
                            extracted_order_reference=str(ai_data.get("extracted_order_reference") or ""),
                            suggested_reply=str(ai_data.get("suggested_reply") or ""),
                            confidence_score=ai_data.get("confidence_score") or 0.9,
                            needs_human_review=True,
                            review_status=TicketAIAnalysis.REVIEW_PENDING,
                            raw_result=ai_data,
                        )

        self.stdout.write(
            self.style.SUCCESS(
                f"✅ Đã dọn sạch dữ liệu test cũ:\n"
                f"   - Xóa {deleted_tickets} ticket test\n"
                f"   - Xóa {deleted_convos} hội thoại test\n"
                f"   - Xóa {deleted_customers} khách hàng test\n"
                f"   - Xóa {deleted_users} tài khoản mẫu @example.com"
            )
        )

        self.stdout.write("\n📊 TỔNG HỢP KHÁCH HÀNG & HỘI THOẠI THẬT CÒN LẠI:")
        by_platform = {}
        for convo in Conversation.objects.select_related("ticket", "ticket__customer", "channel_identity").order_by("platform", "id"):
            plat = convo.platform.upper()
            cname = (
                (convo.ticket.customer.name if (convo.ticket and convo.ticket.customer) else "")
                or (convo.channel_identity.display_name if convo.channel_identity else "")
                or f"Convo #{convo.id}"
            )
            by_platform.setdefault(plat, []).append(
                f"Convo#{convo.id} / Ticket#{convo.ticket_id} — {cname} ({convo.messages.count()} tin)"
            )

        for plat, items in by_platform.items():
            self.stdout.write(f"  [{plat}] ({len(items)} hội thoại):")
            for line in items:
                self.stdout.write(f"    • {line}")

        self.stdout.write(
            f"\nTổng sau làm sạch: {Customer.objects.count()} khách hàng thật | "
            f"{Conversation.objects.count()} hội thoại thật | {Ticket.objects.count()} tickets thật"
        )
