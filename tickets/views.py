import json
import logging
import os

from django.db.models import Count, Q
from django.db.models.functions import Coalesce
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.csrf import csrf_exempt
from django.contrib.auth import get_user_model
from django.db import transaction

from rest_framework import pagination, permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.views import APIView
from rest_framework.response import Response

from users.permissions import IsAdminOnly, IsAdminOrAgent

from tickets.services.outbound import (
    OutboundMessageError,
    OutboundMessageUncertain,
    send_outbound_message,
)

from .models import (
    Category,
    ChannelIdentity,
    Comment,
    Conversation,
    Customer,
    Ticket,
    TicketAIAnalysis,
    TicketHistory,
    TicketMessage,
)

from .serializers import (
    CategorySerializer,
    ChannelIdentitySerializer,
    CommentSerializer,
    ConversationSerializer,
    CustomerSerializer,
    TicketAIAnalysisSerializer,
    TicketHistorySerializer,
    TicketMessageSerializer,
    TicketSerializer,
)

logger = logging.getLogger(__name__)

class TicketPermission(permissions.BasePermission):
    def has_object_permission(self, request, view, obj):
        if request.user.is_superuser or request.user.is_staff:
            return True
        return obj.created_by_id == request.user.id


class TicketPagination(pagination.PageNumberPagination):
    page_size = 8
    page_size_query_param = "page_size"
    max_page_size = 50


class CategoryViewSet(viewsets.ModelViewSet):
    queryset = Category.objects.all()
    serializer_class = CategorySerializer

    def get_permissions(self):
        if self.action in ["create", "update", "partial_update", "destroy"]:
            return [IsAdminOnly()]
        return [permissions.IsAuthenticated()]


class CustomerViewSet(viewsets.ModelViewSet):
    queryset = (
        Customer.objects.prefetch_related(
            "channel_identities",
            "tickets__conversations",
        )
        .all()
        .order_by("-created_at")
    )
    serializer_class = CustomerSerializer
    permission_classes = [IsAdminOrAgent]

    def get_permissions(self):
        if self.action == "destroy":
            return [IsAdminOnly()]
        return [IsAdminOrAgent()]

    def get_queryset(self):
        qs = super().get_queryset()
        search = self.request.query_params.get("search", "").strip()
        if search:
            qs = qs.filter(
                Q(name__icontains=search)
                | Q(phone__icontains=search)
                | Q(email__icontains=search)
                | Q(channel_identities__display_name__icontains=search)
                | Q(channel_identities__platform__icontains=search)
            ).distinct()
        return qs


class ChannelIdentityViewSet(viewsets.ModelViewSet):
    queryset = ChannelIdentity.objects.select_related("customer").all()
    serializer_class = ChannelIdentitySerializer
    permission_classes = [IsAdminOrAgent]


class TicketViewSet(viewsets.ModelViewSet):
    queryset = Ticket.objects.select_related(
        "category",
        "created_by",
        "assigned_to",
        "customer",
    ).prefetch_related("ai_analyses", "conversations").all()

    serializer_class = TicketSerializer
    permission_classes = [permissions.IsAuthenticated, TicketPermission]
    pagination_class = TicketPagination

    def get_queryset(self):
        queryset = self.queryset
        user = self.request.user

        if not (user.is_staff or user.is_superuser):
            queryset = queryset.filter(created_by=user)

        search = self.request.query_params.get("search", "").strip()
        status_filter = self.request.query_params.get("status", "").strip()
        priority = self.request.query_params.get("priority", "").strip()
        category = self.request.query_params.get("category", "").strip()
        ordering = self.request.query_params.get(
            "ordering", "-created_at"
        ).strip()

        if search:
            queryset = queryset.filter(
                Q(title__icontains=search)
                | Q(description__icontains=search)
            )

        if status_filter:
            queryset = queryset.filter(status=status_filter)

        if priority:
            queryset = queryset.filter(priority=priority)

        if category:
            queryset = queryset.filter(category_id=category)

        allowed_ordering = {
            "created_at", "-created_at",
            "updated_at", "-updated_at",
        }
        if ordering in allowed_ordering:
            queryset = queryset.order_by(ordering)

        return queryset

    def get_permissions(self):
        if self.action == "destroy":
            return [IsAdminOnly()]
        return [permission() for permission in self.permission_classes]

    @action(detail=True, methods=["get"])
    def history(self, request, pk=None):
        ticket = self.get_object()

        history = TicketHistory.objects.select_related(
            "actor",
            "from_assignee",
            "to_assignee",
        ).filter(ticket=ticket)

        serializer = TicketHistorySerializer(history, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)

    @action(detail=False, methods=["get"])
    def dashboard(self, request):
        from datetime import timedelta

        # ── Bộ lọc tương tác kiểu Tableau (Cross-Filtering) ──
        f_platform = (request.query_params.get("platform") or "").strip().lower()
        f_sentiment = (request.query_params.get("sentiment") or "").strip().lower()
        f_intent = (request.query_params.get("intent") or "").strip().lower()
        f_status = (request.query_params.get("status") or "").strip().lower()
        f_date = (request.query_params.get("date") or "").strip()
        f_hour_slot_raw = (request.query_params.get("hour_slot") or "").strip()
        f_hour_slot = int(f_hour_slot_raw) if f_hour_slot_raw.isdigit() and 0 <= int(f_hour_slot_raw) <= 5 else None

        # 1. Kênh đang cấu hình hoạt động thực tế từ .env
        active_channels = []
        if os.getenv("TELEGRAM_BOT_TOKEN", "").strip():
            active_channels.append("Telegram")
        if os.getenv("FACEBOOK_PAGE_ACCESS_TOKEN", "").strip():
            active_channels.append("Facebook")
        if os.getenv("INSTAGRAM_ACCESS_TOKEN", "").strip():
            active_channels.append("Instagram")
        if os.getenv("ZALO_OA_ACCESS_TOKEN", "").strip():
            active_channels.append("Zalo")
        if os.getenv("SHOPEE_ACCESS_TOKEN", "").strip() or os.getenv("PANCAKE_SHOPEE_ACCESS_TOKEN", "").strip():
            active_channels.append("Shopee")

        # 2. Nạp dữ liệu gốc 1 lần để lọc chéo chính xác giữa mọi biểu đồ
        all_tickets = list(self.get_queryset())
        all_conversations = list(
            Conversation.objects.select_related(
                "ticket", "ticket__customer", "channel_identity"
            ).all()
        )
        all_messages = list(
            TicketMessage.objects.only(
                "id", "conversation_id", "direction", "created_at"
            ).order_by("conversation_id", "created_at", "id")
        )

        # Lấy bản ghi AI mới nhất cho mỗi Ticket
        latest_ai_by_ticket = {}
        for ai in TicketAIAnalysis.objects.order_by("ticket_id", "-id").only(
            "id", "ticket_id", "predicted_intent", "sentiment", "confidence_score", "raw_result"
        ):
            if ai.ticket_id not in latest_ai_by_ticket:
                latest_ai_by_ticket[ai.ticket_id] = ai

        def norm_sentiment(ai):
            if not ai:
                return ""
            s = (ai.sentiment or "").strip().lower()
            if any(k in s for k in ("tích cực", "positive")):
                return "positive"
            if any(k in s for k in ("tiêu cực", "negative")):
                return "negative"
            return "neutral"

        def norm_intent(ai):
            if not ai:
                return ""
            it = (ai.predicted_intent or "").strip().lower()
            if any(k in it for k in ("khiếu nại", "complaint")):
                return "complaint"
            return "consultation"

        ticket_sentiment = {tid: norm_sentiment(ai) for tid, ai in latest_ai_by_ticket.items()}
        ticket_intent = {tid: norm_intent(ai) for tid, ai in latest_ai_by_ticket.items()}

        # Precompute local date & hour slot cho từng tin nhắn (múi giờ Việt Nam)
        msg_local_date = {}
        msg_hour_slot = {}
        for m in all_messages:
            if m.created_at:
                ldt = timezone.localtime(m.created_at)
                msg_local_date[m.id] = ldt.strftime("%d/%m")
                msg_hour_slot[m.id] = min(5, ldt.hour // 4)

        convo_by_id = {c.id: c for c in all_conversations}
        ticket_to_convos = {}
        for c in all_conversations:
            ticket_to_convos.setdefault(c.ticket_id, []).append(c)

        def norm_status(st):
            s = (st or "open").strip().lower()
            if s in ("closed", "resolved"):
                return "closed"
            if s == "in_progress":
                return "in_progress"
            return "open"

        def apply_cross_filters(exclude=None):
            use_platform = f_platform if exclude != "platform" else ""
            use_sentiment = f_sentiment if exclude != "sentiment" else ""
            use_intent = f_intent if exclude != "intent" else ""
            use_status = f_status if exclude != "status" else ""
            use_date = f_date if exclude != "date" else ""
            use_slot = f_hour_slot if exclude != "hour_slot" else None

            # Bước A: Lọc hội thoại theo platform / sentiment / intent / status
            convos = []
            for c in all_conversations:
                if use_platform and (c.platform or "other").lower() != use_platform:
                    continue
                if use_sentiment and ticket_sentiment.get(c.ticket_id) != use_sentiment:
                    continue
                if use_intent and ticket_intent.get(c.ticket_id) != use_intent:
                    continue
                if use_status:
                    t_st = norm_status(c.ticket.status if c.ticket else "open")
                    if use_status == "pending":
                        if t_st not in ("open", "in_progress"):
                            continue
                    elif t_st != use_status:
                        continue
                convos.append(c)

            convo_ids = {c.id for c in convos}

            # Bước B: Lọc tin nhắn thuộc tập hội thoại trên + theo ngày / khung giờ
            msgs = [m for m in all_messages if m.conversation_id in convo_ids]
            if use_date:
                msgs = [m for m in msgs if msg_local_date.get(m.id) == use_date]
            if use_slot is not None:
                msgs = [m for m in msgs if msg_hour_slot.get(m.id) == use_slot]

            # Nếu đang lọc theo ngày hoặc khung giờ -> thu hẹp tập hội thoại về các hội thoại có hoạt động trong lát đó
            if use_date or use_slot is not None:
                active_cids = {m.conversation_id for m in msgs}
                if use_slot is not None:
                    inbound_cids = {m.conversation_id for m in msgs if m.direction == "inbound"}
                    active_cids = inbound_cids or active_cids
                convos = [c for c in convos if c.id in active_cids]
                convo_ids = {c.id for c in convos}

            # Bước C: Lọc tập Ticket tương ứng
            has_any_filter = bool(use_platform or use_sentiment or use_intent or use_status or use_date or use_slot is not None)
            if has_any_filter:
                matched_tids = {c.ticket_id for c in convos}
                if not use_platform and not use_date and use_slot is None:
                    for t in all_tickets:
                        ok_s = (not use_sentiment) or (ticket_sentiment.get(t.id) == use_sentiment)
                        ok_i = (not use_intent) or (ticket_intent.get(t.id) == use_intent)
                        t_st = norm_status(t.status)
                        ok_st = (
                            (not use_status)
                            or (use_status == "pending" and t_st in ("open", "in_progress"))
                            or (t_st == use_status)
                        )
                        if ok_s and ok_i and ok_st:
                            matched_tids.add(t.id)
                tickets = [t for t in all_tickets if t.id in matched_tids]
            else:
                tickets = list(all_tickets)

            return tickets, convos, msgs

        # Tập dữ liệu chính (áp dụng TẤT CẢ bộ lọc đang bật) cho Hero, KPI, Breakdown & Priority List
        f_tickets, f_convos, f_msgs = apply_cross_filters(exclude=None)

        by_status = {}
        by_priority = {}
        for t in f_tickets:
            by_status[t.status] = by_status.get(t.status, 0) + 1
            by_priority[t.priority] = by_priority.get(t.priority, 0) + 1

        total_tickets = len(f_tickets)
        open_count = by_status.get(Ticket.STATUS_OPEN, 0)
        in_progress_count = by_status.get(Ticket.STATUS_IN_PROGRESS, 0)
        resolved_count = by_status.get(Ticket.STATUS_RESOLVED, 0)
        closed_count = by_status.get(Ticket.STATUS_CLOSED, 0)
        cancelled_count = by_status.get(Ticket.STATUS_CANCELLED, 0)

        tickets_need_action = open_count + in_progress_count
        resolved_total = resolved_count + closed_count
        resolved_rate_pct = (
            round((resolved_total / total_tickets) * 100, 1)
            if total_tickets > 0
            else 0.0
        )

        conversations_total = len(f_convos)
        has_global_filter = bool(f_platform or f_sentiment or f_intent or f_status or f_date or f_hour_slot is not None)
        if has_global_filter:
            cust_ids = {t.customer_id for t in f_tickets if t.customer_id}
            ident_ids = {c.channel_identity_id for c in f_convos if c.channel_identity_id}
            customers_total = len(cust_ids)
            channel_identities_total = len(ident_ids)
        else:
            customers_total = Customer.objects.count()
            channel_identities_total = ChannelIdentity.objects.count()

        messages_total = len(f_msgs)
        messages_inbound = sum(1 for m in f_msgs if m.direction == "inbound")
        messages_outbound = sum(1 for m in f_msgs if m.direction == "outbound")

        # Tính SLA (thời gian phản hồi trung bình) trên tập tin nhắn đã lọc
        response_deltas_short = []
        response_deltas_all = []
        current_convo_id = None
        waiting_inbound_ts = None
        for m in f_msgs:
            if m.conversation_id != current_convo_id:
                current_convo_id = m.conversation_id
                waiting_inbound_ts = None
            if m.direction == "inbound":
                if waiting_inbound_ts is None and m.created_at:
                    waiting_inbound_ts = m.created_at
            elif m.direction == "outbound" and waiting_inbound_ts and m.created_at:
                delta_sec = (m.created_at - waiting_inbound_ts).total_seconds()
                if delta_sec >= 0:
                    response_deltas_all.append(delta_sec)
                    if delta_sec <= 86400:
                        response_deltas_short.append(delta_sec)
                waiting_inbound_ts = None

        used_deltas = response_deltas_short or response_deltas_all
        avg_response_seconds = (
            round(sum(used_deltas) / len(used_deltas), 1)
            if used_deltas
            else None
        )

        # ── Biểu đồ 1: Lưu lượng 7 ngày gần nhất (exclude='date' để giữ đường 7 ngày khi bấm chọn 1 ngày) ──
        _, _, msgs_for_7d = apply_cross_filters(exclude="date")
        now_local = timezone.localtime(timezone.now())
        today_local = now_local.date()
        day_keys = [today_local - timedelta(days=offset) for offset in range(6, -1, -1)]
        day_labels = [d.strftime("%d/%m") for d in day_keys]
        daily_map = {lbl: {"inbound": 0, "outbound": 0} for lbl in day_labels}
        for m in msgs_for_7d:
            lbl = msg_local_date.get(m.id)
            if lbl in daily_map:
                if m.direction == "inbound":
                    daily_map[lbl]["inbound"] += 1
                elif m.direction == "outbound":
                    daily_map[lbl]["outbound"] += 1

        messages_last_7_days = {
            "labels": day_labels,
            "inbound": [daily_map[lbl]["inbound"] for lbl in day_labels],
            "outbound": [daily_map[lbl]["outbound"] for lbl in day_labels],
        }

        # ── Biểu đồ 2: Kênh tương tác (exclude='platform' để vẫn chuyển kênh được trên Doughnut) ──
        _, convos_for_channel, _ = apply_cross_filters(exclude="platform")
        platform_meta = {
            "telegram": ("Telegram", "#38BDF8"),
            "facebook": ("Facebook", "#3B82F6"),
            "instagram": ("Instagram", "#EC4899"),
            "zalo": ("Zalo", "#06B6D4"),
            "tiktok_shop": ("TikTok Shop", "#F43F5E"),
            "shopee": ("Shopee", "#F97316"),
            "website": ("Website", "#8B5CF6"),
            "other": ("Khác", "#94A3B8"),
        }
        platform_counts = {}
        for c in convos_for_channel:
            pk = (c.platform or "other").lower()
            platform_counts[pk] = platform_counts.get(pk, 0) + 1
        total_ch_convos = len(convos_for_channel)
        channel_breakdown = []
        for p_key, p_count in sorted(platform_counts.items(), key=lambda x: -x[1]):
            label, color = platform_meta.get(p_key, ("Khác", "#94A3B8"))
            pct = round((p_count / total_ch_convos) * 100, 1) if total_ch_convos > 0 else 0.0
            channel_breakdown.append({
                "key": p_key,
                "label": label,
                "count": p_count,
                "pct": pct,
                "color": color,
            })

        # ── Biểu đồ 3: Khung giờ cao điểm Peak Hours (exclude='hour_slot') ──
        _, _, msgs_for_peak = apply_cross_filters(exclude="hour_slot")
        peak_labels = ["00–04h", "04–08h", "08–12h", "12–16h", "16–20h", "20–24h"]
        peak_counts = [0] * 6
        for m in msgs_for_peak:
            if m.direction == "inbound" and m.id in msg_hour_slot:
                peak_counts[msg_hour_slot[m.id]] += 1
        busiest_idx = max(range(6), key=lambda i: peak_counts[i]) if any(peak_counts) else None
        busiest_slot = peak_labels[busiest_idx] if busiest_idx is not None else "Chưa có dữ liệu"

        # ── Biểu đồ 5: Tình trạng xử lý Ticket theo Kênh (Stacked Bar, exclude='status') ──
        _, convos_for_status_ch, _ = apply_cross_filters(exclude="status")
        status_ch_map = {}
        for c in convos_for_status_ch:
            pk = (c.platform or "other").lower()
            if pk not in status_ch_map:
                lbl, clr = platform_meta.get(pk, ("Khác", "#94A3B8"))
                status_ch_map[pk] = {"key": pk, "label": lbl, "color": clr, "open": 0, "in_progress": 0, "closed": 0}
            st = norm_status(c.ticket.status if c.ticket else "open")
            status_ch_map[pk][st] += 1
        status_by_channel = sorted(
            status_ch_map.values(),
            key=lambda x: -(x["open"] + x["in_progress"] + x["closed"]),
        )

        # ── Biểu đồ 4: Cảm xúc AI Doughnut (exclude='sentiment') & Phân loại AI (exclude='intent') ──
        tickets_for_sentiment, _, _ = apply_cross_filters(exclude="sentiment")
        sentiment_chart_counts = {"positive": 0, "neutral": 0, "negative": 0}
        for t in tickets_for_sentiment:
            s = ticket_sentiment.get(t.id)
            if s in sentiment_chart_counts:
                sentiment_chart_counts[s] += 1

        tickets_for_intent, _, _ = apply_cross_filters(exclude="intent")
        intent_chart_counts = {"complaint": 0, "consultation": 0}
        for t in tickets_for_intent:
            it = ticket_intent.get(t.id)
            if it in intent_chart_counts:
                intent_chart_counts[it] += 1

        # Độ tin cậy AI & thống kê trên tập đã lọc đầy đủ
        confidence_scores = []
        filtered_sentiment_counts = {"positive": 0, "neutral": 0, "negative": 0}
        filtered_intent_counts = {"complaint": 0, "consultation": 0}
        analyzed_filtered_count = 0
        for t in f_tickets:
            ai = latest_ai_by_ticket.get(t.id)
            if not ai:
                continue
            analyzed_filtered_count += 1
            s = ticket_sentiment.get(t.id)
            if s in filtered_sentiment_counts:
                filtered_sentiment_counts[s] += 1
            it = ticket_intent.get(t.id)
            if it in filtered_intent_counts:
                filtered_intent_counts[it] += 1
            if ai.confidence_score is not None:
                confidence_scores.append(float(ai.confidence_score))

        avg_ai_confidence_pct = (
            round((sum(confidence_scores) / len(confidence_scores)) * 100, 1)
            if confidence_scores
            else 0.0
        )

        # Cảnh báo cảm xúc tiêu cực chưa đóng & danh sách ưu tiên xử lý
        active_negative_count = 0
        priority_conversations = []
        for cv in sorted(
            f_convos,
            key=lambda c: (c.last_message_at.timestamp() if c.last_message_at else 0, c.id),
            reverse=True,
        ):
            t = cv.ticket
            if not t or t.status in (Ticket.STATUS_CLOSED, Ticket.STATUS_RESOLVED, Ticket.STATUS_CANCELLED):
                continue
            ai = latest_ai_by_ticket.get(t.id)
            s = ticket_sentiment.get(t.id)
            it = ticket_intent.get(t.id)
            is_neg = s == "negative"
            is_complaint = it == "complaint"

            if is_neg:
                active_negative_count += 1

            if is_neg or is_complaint:
                raw_dict = ai.raw_result if (ai and isinstance(ai.raw_result, dict)) else {}
                cust_name = (
                    (t.customer.name if t.customer else "")
                    or (cv.channel_identity.display_name if cv.channel_identity else "")
                    or f"Khách #{cv.id}"
                )
                priority_conversations.append({
                    "conversation_id": cv.id,
                    "ticket_id": t.id,
                    "customer_name": cust_name,
                    "platform": cv.platform,
                    "ticket_status": t.status,
                    "sentiment": "Tiêu cực" if is_neg else ("Tích cực" if s == "positive" else "Trung tính"),
                    "intent": "Khiếu nại" if is_complaint else "Tư vấn",
                    "reason": str(raw_dict.get("reason") or t.title or ""),
                    "_sort_neg": 0 if is_neg else 1,
                })

        priority_conversations.sort(key=lambda item: item["_sort_neg"])
        for item in priority_conversations:
            item.pop("_sort_neg", None)

        recent = sorted(f_tickets, key=lambda t: t.created_at, reverse=True)[:5]

        payload = {
            "total": total_tickets,
            "open": open_count,
            "in_progress": in_progress_count,
            "resolved": resolved_count,
            "closed": closed_count,
            "cancelled": cancelled_count,
            "critical": by_priority.get(Ticket.PRIORITY_CRITICAL, 0),
            "by_status": by_status,
            "by_priority": by_priority,
            "recent": TicketSerializer(
                recent,
                many=True,
                context={"request": request},
            ).data,
            "applied_filters": {
                "platform": f_platform,
                "sentiment": f_sentiment,
                "intent": f_intent,
                "status": f_status,
                "date": f_date,
                "hour_slot": f_hour_slot,
            },
            "status_by_channel": status_by_channel,
            "active_channels": active_channels,
            "conversations_total": conversations_total,
            "tickets_need_action": tickets_need_action,
            "resolved_rate_pct": resolved_rate_pct,
            "avg_ai_confidence_pct": avg_ai_confidence_pct,
            "messages_total": messages_total,
            "messages_inbound": messages_inbound,
            "messages_outbound": messages_outbound,
            "customers_total": customers_total,
            "channel_identities_total": channel_identities_total,
            "active_negative_count": active_negative_count,
            "avg_response_seconds": avg_response_seconds,
            "response_sample_count": len(used_deltas),
            "messages_last_7_days": messages_last_7_days,
            "channel_breakdown": channel_breakdown,
            "peak_hours": {
                "labels": peak_labels,
                "counts": peak_counts,
                "busiest_slot": busiest_slot,
            },
            "ai_breakdown": {
                "analyzed_tickets_count": analyzed_filtered_count,
                "sentiment": sentiment_chart_counts,
                "sentiment_filtered": filtered_sentiment_counts,
                "intent": intent_chart_counts,
                "intent_filtered": filtered_intent_counts,
            },
            "priority_conversations": priority_conversations[:5],
        }

        return Response(payload, status=status.HTTP_200_OK)


class ConversationViewSet(viewsets.ModelViewSet):
    queryset = (
        Conversation.objects.select_related(
            "ticket",
            "channel_identity",
        )
        .prefetch_related("messages")
        .annotate(sort_activity_at=Coalesce("last_message_at", "created_at"))
        .order_by("-sort_activity_at", "-id")
    )

    serializer_class = ConversationSerializer
    permission_classes = [IsAdminOrAgent]

    def get_serializer_class(self):
        if self.action == "messages":
            return TicketMessageSerializer

        return super().get_serializer_class()

    @action(detail=True, methods=["get", "post"])
    def messages(self, request, pk=None):
        conversation = self.get_object()

        # 1. Lấy lịch sử tin nhắn
        if request.method == "GET":
            messages = TicketMessage.objects.filter(
                conversation=conversation
            ).select_related("sender_user").order_by("created_at")

            serializer = TicketMessageSerializer(messages, many=True)
            return Response(serializer.data, status=status.HTTP_200_OK)

        # 2. Tự động mở lại hội thoại nếu đang ở trạng thái đóng khi tư vấn viên chủ động trả lời
        if conversation.status != "open":
            conversation.status = "open"
            conversation.save(update_fields=["status"])
            if conversation.ticket and conversation.ticket.status == "closed":
                conversation.ticket.status = "in_progress"
                conversation.ticket.save(update_fields=["status"])

        # 3. Kiểm tra nội dung
        content = request.data.get("content", "")

        if not isinstance(content, str) or not content.strip():
            return Response(
                {"content": ["This field is required."]},
                status=status.HTTP_400_BAD_REQUEST,
            )

        content = content.strip()
        message_type = request.data.get("message_type", "text")

        # Hiện tại chỉ hỗ trợ tin nhắn văn bản
        if message_type != "text":
            return Response(
                {"message_type": ["Only text messages are supported."]},
                status=status.HTTP_400_BAD_REQUEST,
            )

        serializer = TicketMessageSerializer(
            data={
                "content": content,
                "message_type": message_type,
            },
            context={"request": request},
        )

        if not serializer.is_valid():
            return Response(
                serializer.errors,
                status=status.HTTP_400_BAD_REQUEST,
            )

        # 4. Lưu tin nhắn trước khi gửi ra nền tảng
        message = serializer.save(
            conversation=conversation,
            direction="outbound",
            sender_type="agent",
            sender_user=request.user,
            delivery_status="pending",
        )

        # 5. Gửi tin nhắn đến nền tảng tương ứng
        try:
            external_message_id = send_outbound_message(
                conversation,
                content,
            )

        except OutboundMessageUncertain as exc:
            # Timeout: chưa biết nền tảng đã nhận tin hay chưa.
            # Giữ pending, không tự động gửi lại.
            message.error_message = str(exc)
            message.save(update_fields=["error_message"])

            return Response(
                {
                    "detail": "Message delivery status is uncertain.",
                    "delivery_status": "pending",
                    "error": str(exc),
                    "message": TicketMessageSerializer(message).data,
                },
                status=status.HTTP_504_GATEWAY_TIMEOUT,
            )

        except OutboundMessageError as exc:
            # Lỗi được xác định là gửi thất bại
            message.delivery_status = "failed"
            message.error_message = str(exc)
            message.save(
                update_fields=["delivery_status", "error_message"]
            )

            return Response(
                {
                    "detail": "Message could not be sent.",
                    "delivery_status": "failed",
                    "error": str(exc),
                    "message": TicketMessageSerializer(message).data,
                },
                status=status.HTTP_502_BAD_GATEWAY,
            )

        except Exception:
            # Lỗi ngoài dự kiến: không khẳng định gửi thất bại
            logger.exception(
                "Unexpected error while sending outbound message. "
                "Message ID: %s",
                message.id,
            )

            message.error_message = (
                "Lỗi hệ thống ngoài dự kiến. "
                "Chưa xác định được kết quả gửi tin nhắn."
            )
            message.save(update_fields=["error_message"])

            return Response(
                {
                    "detail": "Unexpected error. Delivery status is uncertain.",
                    "delivery_status": "pending",
                    "message": TicketMessageSerializer(message).data,
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        # 6. Ghi nhận kết quả gửi thành công
        message.delivery_status = "sent"
        message.external_message_id = external_message_id
        message.sent_at = timezone.now()
        message.error_message = ""

        message.save(
            update_fields=[
                "delivery_status",
                "external_message_id",
                "sent_at",
                "error_message",
            ]
        )

        # Chỉ cập nhật thời điểm hoạt động sau khi gửi thành công
        conversation.last_message_at = message.sent_at
        conversation.save(update_fields=["last_message_at"])

        # Lưu ý: KHÔNG chạy lại đánh giá cảm xúc AI khi nhân viên trả lời (AI chỉ đọc tin nhắn của khách hàng)

        return Response(
            TicketMessageSerializer(message).data,
            status=status.HTTP_201_CREATED,
        )


class TicketAIAnalysisViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = TicketAIAnalysis.objects.select_related(
        "ticket",
        "source_message",
        "predicted_category",
        "suggested_assignee",
    ).all().order_by("-created_at")

    serializer_class = TicketAIAnalysisSerializer
    permission_classes = [IsAdminOrAgent]

    def get_queryset(self):
        queryset = super().get_queryset()
        ticket_id = self.request.query_params.get("ticket")

        if ticket_id:
            try:
                ticket = Ticket.objects.select_related("category").filter(id=ticket_id).first()
                if ticket:
                    conversation = ticket.conversations.order_by("-id").first()
                    if conversation:
                        latest_msg = conversation.messages.filter(direction="inbound").order_by("-id").first()
                        if latest_msg:
                            from tickets.services.ai import (
                                ENGINE_VERSION,
                                analyze_conversation_fast,
                                has_llm_api_key,
                                schedule_conversation_ai_refresh,
                            )

                            latest_ai = TicketAIAnalysis.objects.filter(ticket=ticket).order_by("-id").first()
                            latest_raw = latest_ai.raw_result if (latest_ai and isinstance(latest_ai.raw_result, dict)) else {}
                            has_llm_key = has_llm_api_key()
                            needs_llm_upgrade = (
                                has_llm_key
                                and latest_raw.get("analysis_mode") != "llm-context"
                                and not latest_raw.get("llm_attempted")
                            )
                            needs_refresh = (
                                latest_ai is None
                                or latest_ai.source_message_id != latest_msg.id
                                or latest_raw.get("engine_version") != ENGINE_VERSION
                                or needs_llm_upgrade
                            )

                            if needs_refresh:
                                # Nếu chưa có phân tích nào hoặc chưa dùng LLM key -> tạo nhanh (<1ms) để hiển thị tức thì
                                if latest_ai is None or not has_llm_key:
                                    ai_data = analyze_conversation_fast(conversation)
                                    if ai_data:
                                        urgency = str(ai_data.get("urgency") or "medium").lower()
                                        if urgency in ["critical", "high", "medium", "low"]:
                                            ticket.priority = urgency
                                        extracted_order = str(ai_data.get("extracted_order_reference") or "").strip()
                                        update_fields = ["priority"]
                                        if extracted_order and not ticket.order_reference:
                                            ticket.order_reference = extracted_order[:100]
                                            update_fields.append("order_reference")
                                        ticket.save(update_fields=update_fields)

                                        TicketAIAnalysis.objects.create(
                                            ticket=ticket,
                                            source_message=latest_msg,
                                            model_name=str(ai_data.get("model_name") or "migcool-ai"),
                                            predicted_category=ticket.category,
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

                                # Nếu có Gemini/OpenAI key -> đẩy chạy nền (KHÔNG bao giờ block HTTP GET)
                                if has_llm_key:
                                    schedule_conversation_ai_refresh(conversation.id, delay=0.1)
            except Exception as e:
                logger.warning(f"Error auto-refreshing AI analysis: {e}")

            queryset = queryset.filter(ticket_id=ticket_id)

        return queryset


class TicketCommentListCreateView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get_ticket(self, ticket_id):
        return get_object_or_404(Ticket, id=ticket_id)

    def check_ticket_access(self, request, ticket):
        is_staff = request.user.is_staff or request.user.is_superuser

        if not is_staff and ticket.created_by_id != request.user.id:
            return Response(
                {"detail": "You do not have permission to access this ticket."},
                status=status.HTTP_403_FORBIDDEN,
            )

        return None

    def get(self, request, ticket_id):
        ticket = self.get_ticket(ticket_id)

        denial = self.check_ticket_access(request, ticket)
        if denial:
            return denial

        comments = Comment.objects.select_related(
            "ticket", "author"
        ).filter(ticket=ticket)

        # Khách hàng chỉ được xem bình luận công khai.
        if not (request.user.is_staff or request.user.is_superuser):
            comments = comments.filter(is_internal=False)

        serializer = CommentSerializer(
            comments,
            many=True,
            context={"request": request},
        )
        return Response(serializer.data, status=status.HTTP_200_OK)

    def post(self, request, ticket_id):
        ticket = self.get_ticket(ticket_id)

        denial = self.check_ticket_access(request, ticket)
        if denial:
            return denial

        serializer = CommentSerializer(
            data=request.data,
            context={"request": request, "ticket": ticket},
        )

        if serializer.is_valid():
            comment = serializer.save(ticket=ticket)
            return Response(
                CommentSerializer(
                    comment,
                    context={"request": request},
                ).data,
                status=status.HTTP_201_CREATED,
            )

        return Response(
            serializer.errors,
            status=status.HTTP_400_BAD_REQUEST,
        )


class TelegramWebhookAPIView(APIView):
    """
    Webhook tiếp nhận tin nhắn trực tiếp từ Telegram Bot API.
    """
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        data = request.data or {}
        msg = data.get("message")
        if not msg or "text" not in msg:
            return Response({"ok": True}, status=status.HTTP_200_OK)

        chat = msg.get("chat", {})
        sender = msg.get("from", {})
        chat_id = str(chat.get("id"))
        sender_id = str(sender.get("id"))
        message_id = str(msg.get("message_id"))
        text = msg.get("text", "")

        full_name = f"{sender.get('first_name', '')} {sender.get('last_name', '')}".strip()
        display_name = full_name or sender.get("username") or f"Telegram User {sender_id}"
        bot_username = os.getenv("TELEGRAM_BOT_USERNAME", "@migcool_bot")

        try:
            from tickets.services.inbound import process_inbound_message
            process_inbound_message(
                platform="telegram",
                external_account_id=bot_username,
                external_conversation_id=chat_id,
                external_customer_id=sender_id,
                external_message_id=message_id,
                content=text,
                display_name=display_name,
            )
        except Exception as e:
            logger.exception(f"Lỗi xử lý webhook Telegram: {e}")

        return Response({"ok": True}, status=status.HTTP_200_OK)


@method_decorator(csrf_exempt, name="dispatch")
class FacebookWebhookAPIView(View):
    """
    Webhook tiếp nhận tin nhắn trực tiếp từ Facebook Messenger (Meta Developers):
    - Dùng Django View thuần để KHÔNG bị DRF chặn 406 Not Acceptable theo header Accept.
    - GET: Xác minh Webhook với Meta (hub.mode, hub.verify_token, hub.challenge)
    - POST: Tiếp nhận tin nhắn/ảnh/nhãn dán/postback và đồng bộ vào Migcool + Gemini AI
    """

    def get(self, request):
        mode = request.GET.get("hub.mode", "").strip()
        token = request.GET.get("hub.verify_token", "").strip()
        challenge = request.GET.get("hub.challenge", "").strip()

        expected_tokens = {
            os.getenv("FACEBOOK_WEBHOOK_VERIFY_TOKEN", "migcool_fb_verify_2026").strip(),
            os.getenv("INSTAGRAM_WEBHOOK_VERIFY_TOKEN", "migcool_ig_verify_2026").strip(),
            "migcool_fb_verify_2026",
            "migcool_ig_verify_2026",
        }

        if mode == "subscribe" and token and token in expected_tokens:
            logger.info("Facebook Messenger webhook verified successfully.")
            return HttpResponse(challenge, content_type="text/plain", status=200)

        logger.warning("Facebook Messenger webhook verification failed (invalid token or mode).")
        return HttpResponse("Forbidden", content_type="text/plain", status=403)

    def post(self, request):
        try:
            payload = json.loads(request.body.decode("utf-8")) if request.body else {}
        except ValueError:
            payload = {}

        try:
            if isinstance(payload, dict) and payload.get("object") == "instagram":
                from tickets.services.instagram import handle_instagram_webhook_payload
                results = handle_instagram_webhook_payload(payload)
                if results:
                    logger.info("Processed %d Instagram webhook event(s) via /facebook/.", len(results))
            else:
                from tickets.services.facebook import handle_facebook_webhook_payload
                results = handle_facebook_webhook_payload(payload)
                if results:
                    logger.info("Processed %d Facebook webhook event(s).", len(results))
        except Exception as exc:
            logger.exception(f"Lỗi xử lý webhook Meta: {exc}")

        # Meta yêu cầu phản hồi HTTP 200 nhanh để không retry lặp lại
        return HttpResponse("EVENT_RECEIVED", content_type="text/plain", status=200)


@method_decorator(csrf_exempt, name="dispatch")
class InstagramWebhookAPIView(View):
    """
    Webhook tiếp nhận tin nhắn trực tiếp từ Instagram DM (Meta Developers):
    - Dùng Django View thuần để KHÔNG bị DRF chặn 406 Not Acceptable theo header Accept.
    - GET: Xác minh Webhook với Meta (hub.mode, hub.verify_token, hub.challenge)
    - POST: Tiếp nhận tin nhắn/ảnh/reel/story mention từ Instagram và đồng bộ vào Migcool + Gemini AI
    """

    def get(self, request):
        mode = request.GET.get("hub.mode", "").strip()
        token = request.GET.get("hub.verify_token", "").strip()
        challenge = request.GET.get("hub.challenge", "").strip()

        expected_tokens = {
            os.getenv("INSTAGRAM_WEBHOOK_VERIFY_TOKEN", "migcool_ig_verify_2026").strip(),
            os.getenv("FACEBOOK_WEBHOOK_VERIFY_TOKEN", "migcool_fb_verify_2026").strip(),
            "migcool_ig_verify_2026",
            "migcool_fb_verify_2026",
        }

        if mode == "subscribe" and token and token in expected_tokens:
            logger.info("Instagram webhook verified successfully.")
            return HttpResponse(challenge, content_type="text/plain", status=200)

        logger.warning("Instagram webhook verification failed (invalid token or mode).")
        return HttpResponse("Forbidden", content_type="text/plain", status=403)

    def post(self, request):
        try:
            payload = json.loads(request.body.decode("utf-8")) if request.body else {}
        except ValueError:
            payload = {}

        try:
            from tickets.services.instagram import handle_instagram_webhook_payload

            results = handle_instagram_webhook_payload(payload)
            if results:
                logger.info("Processed %d Instagram webhook event(s).", len(results))
        except Exception as exc:
            logger.exception(f"Lỗi xử lý webhook Instagram: {exc}")

        return HttpResponse("EVENT_RECEIVED", content_type="text/plain", status=200)



















