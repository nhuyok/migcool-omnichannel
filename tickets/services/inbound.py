import logging
from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone

from tickets.models import (
    Category,
    ChannelIdentity,
    Conversation,
    Customer,
    Ticket,
    TicketAIAnalysis,
    TicketMessage,
)
from tickets.services.ai import (
    _truncate_smart,
    analyze_conversation_fast,
    build_provisional_ticket_title,
    has_llm_api_key,
    schedule_conversation_ai_refresh,
    should_auto_update_ticket_title,
)

logger = logging.getLogger(__name__)


def process_inbound_message(
    platform,
    external_account_id,
    external_conversation_id,
    external_message_id,
    content,
    external_customer_id="",
    display_name="",
    message_type="text",
    ai_data=None,
):
    """
    Xử lý tin nhắn khách hàng gửi vào từ bất kỳ kênh nào (Telegram, Facebook, Zalo...):
    1. Kiểm tra chống trùng lặp tin nhắn
    2. Định danh khách hàng (Customer) & Kênh liên kết (ChannelIdentity)
    3. Tìm hoặc mở mới Ticket & Conversation
    4. Lưu tin nhắn vào DB
    5. Tự động chạy AI phân tích (nếu chưa có ai_data từ bên ngoài)
    """
    platform = (platform or "other").strip().lower()
    external_account_id = str(external_account_id or "").strip()
    external_conversation_id = str(external_conversation_id or "").strip()
    external_message_id = str(external_message_id or "").strip()
    external_customer_id = str(external_customer_id or "").strip()
    display_name = str(display_name or "").strip()
    content = str(content or "").strip()

    if not content:
        content = "[Tin nhắn đa phương tiện / Nhãn dán]"

    with transaction.atomic():
        # 1. Kiểm tra trùng lặp
        if external_message_id:
            existing_message = TicketMessage.objects.filter(
                conversation__platform=platform,
                external_message_id=external_message_id,
            ).first()

            if existing_message:
                return {
                    "duplicate": True,
                    "message": existing_message,
                    "conversation": existing_message.conversation,
                    "ticket": existing_message.conversation.ticket,
                    "ai_analysis": existing_message.ai_analyses.first(),
                }

        # 2. Tìm hoặc tạo hệ thống user mặc định (admin)
        User = get_user_model()
        system_user = (
            User.objects.filter(is_superuser=True).order_by("id").first()
            or User.objects.order_by("id").first()
        )

        customer_name = display_name or external_customer_id or f"Khách {platform.capitalize()}"

        # 3. Tìm hội thoại đã tồn tại (nếu đã đóng thì tái sử dụng và tự động mở lại)
        convo_qs = Conversation.objects.filter(
            platform=platform,
            external_conversation_id=external_conversation_id,
        )
        if external_account_id:
            convo_qs = convo_qs.filter(external_account_id=external_account_id)
        conversation = (
            convo_qs.select_related("ticket", "channel_identity", "channel_identity__customer")
            .order_by("-id")
            .first()
        )

        if conversation is not None:
            # Tự động mở lại cuộc hội thoại nếu đang đóng
            if conversation.status != "open":
                conversation.status = "open"
                conversation.save(update_fields=["status", "updated_at"])

            ticket = conversation.ticket
            if ticket and ticket.status == "closed":
                ticket.status = "open"
                ticket.closed_at = None
                ticket.save(update_fields=["status", "closed_at", "updated_at"])

            identity = conversation.channel_identity
            if identity and display_name and identity.display_name != display_name:
                identity.display_name = display_name
                identity.save(update_fields=["display_name", "updated_at"])
                if identity.customer and identity.customer.name.startswith("Facebook User ") and not display_name.startswith("Facebook User "):
                    identity.customer.name = display_name
                    identity.customer.save(update_fields=["name", "updated_at"])
        else:
            # Tìm danh tính khách hàng (khớp đúng ràng buộc duy nhất theo platform + account + customer)
            identity = None
            if external_customer_id:
                id_qs = ChannelIdentity.objects.filter(
                    platform=platform,
                    external_customer_id=external_customer_id,
                )
                if external_account_id:
                    identity = id_qs.filter(external_account_id=external_account_id).first()
                if identity is None:
                    identity = id_qs.first()

            if identity is not None:
                customer = identity.customer or Customer.objects.create(name=customer_name)
                if not identity.customer:
                    identity.customer = customer
                if display_name and identity.display_name != display_name:
                    identity.display_name = display_name
                if external_account_id and identity.external_account_id != external_account_id:
                    identity.external_account_id = external_account_id
                identity.save()
                if (
                    display_name
                    and customer.name.startswith("Facebook User ")
                    and not display_name.startswith("Facebook User ")
                ):
                    customer.name = display_name
                    customer.save(update_fields=["name", "updated_at"])
            else:
                customer = Customer.objects.create(name=customer_name)
                identity = ChannelIdentity.objects.create(
                    customer=customer,
                    platform=platform,
                    external_customer_id=external_customer_id or external_conversation_id,
                    external_account_id=external_account_id,
                    display_name=customer_name,
                    identity_status="verified" if platform == "telegram" else "unverified",
                )

            # Lấy danh mục mặc định
            default_category = (
                Category.objects.filter(name__icontains="Chưa phân loại").first()
                or Category.objects.first()
            )

            # Tạo Ticket mới với tiêu đề ngắn gọn, sạch URL và không dùng câu chào làm tiêu đề
            provisional_title = build_provisional_ticket_title(
                content=content,
                platform=platform,
                customer_name=customer_name,
            )
            ticket = Ticket.objects.create(
                title=provisional_title,
                description=content,
                category=default_category,
                created_by=system_user,
                customer=customer,
                status="open",
                priority="medium",
            )

            # Tạo Conversation mới
            conversation = Conversation.objects.create(
                ticket=ticket,
                channel_identity=identity,
                platform=platform,
                external_account_id=external_account_id,
                external_conversation_id=external_conversation_id,
                status="open",
                last_message_at=timezone.now(),
            )

        # 4. Lưu tin nhắn vào DB
        now = timezone.now()
        message = TicketMessage.objects.create(
            conversation=conversation,
            external_message_id=external_message_id,
            direction="inbound",
            sender_type="customer",
            sender_user=None,
            content=content,
            message_type=message_type,
            delivery_status=TicketMessage.DELIVERY_RECEIVED,
            external_created_at=now,
        )

        conversation.last_message_at = now
        conversation.save(update_fields=["last_message_at"])

        # 5. Phân tích AI tức thì (<1ms, KHÔNG chặn nhận tin/khóa SQLite)
        #    Nếu có Gemini/OpenAI key -> tự động gọi LLM nâng cấp ở tiến trình nền ngay sau khi commit DB
        should_schedule_llm = False
        if not ai_data:
            all_cats = list(Category.objects.all())
            ai_data = analyze_conversation_fast(conversation, all_cats)
            should_schedule_llm = has_llm_api_key()

        ai_analysis = None
        if ai_data and isinstance(ai_data, dict):
            # Tìm category phù hợp nếu AI gợi ý
            cat_obj = None
            cat_name = ai_data.get("predicted_category_name")
            if cat_name:
                cat_obj = Category.objects.filter(name__icontains=cat_name).first()

            urgency = str(ai_data.get("urgency") or "medium").lower()
            update_fields = []
            if urgency in ["critical", "high", "medium", "low"] and ticket.priority != urgency:
                ticket.priority = urgency
                update_fields.append("priority")
            if cat_obj and ticket.category != cat_obj:
                ticket.category = cat_obj
                update_fields.append("category")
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
            if update_fields:
                ticket.save(update_fields=update_fields)

            ai_analysis = TicketAIAnalysis.objects.create(
                ticket=ticket,
                source_message=message,
                model_name=str(ai_data.get("model_name") or "migcool-ai"),
                predicted_category=cat_obj,
                predicted_intent=str(ai_data.get("predicted_intent") or "Hỗ trợ khách hàng"),
                sentiment=str(ai_data.get("sentiment") or "neutral"),
                urgency=urgency,
                extracted_order_reference=str(ai_data.get("extracted_order_reference") or ""),
                suggested_reply=str(ai_data.get("suggested_reply") or ""),
                confidence_score=ai_data.get("confidence_score") or 0.9,
                needs_human_review=True,
                review_status=TicketAIAnalysis.REVIEW_PENDING,
                raw_result=ai_data,
            )

        if should_schedule_llm:
            convo_id = conversation.id
            transaction.on_commit(lambda: schedule_conversation_ai_refresh(convo_id, delay=0.5))

        return {
            "duplicate": False,
            "message": message,
            "conversation": conversation,
            "ticket": ticket,
            "ai_analysis": ai_analysis,
        }
