
from rest_framework import serializers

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


class CategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = [
            "id", "name", "description",
            "created_at", "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]


class CustomerSerializer(serializers.ModelSerializer):
    platforms = serializers.SerializerMethodField()
    latest_conversation_id = serializers.SerializerMethodField()

    class Meta:
        model = Customer
        fields = [
            "id", "name", "phone", "email",
            "platforms", "latest_conversation_id",
            "created_at", "updated_at",
        ]
        read_only_fields = [
            "id", "platforms", "latest_conversation_id",
            "created_at", "updated_at",
        ]

    def get_platforms(self, obj):
        seen = []
        for ident in obj.channel_identities.all():
            p = (ident.platform or "").lower()
            if p and p not in seen:
                seen.append(p)
        if not seen:
            for t in obj.tickets.all():
                for cv in t.conversations.all():
                    p = (cv.platform or "").lower()
                    if p and p not in seen:
                        seen.append(p)
        return seen

    def get_latest_conversation_id(self, obj):
        convos = []
        for t in obj.tickets.all():
            convos.extend(list(t.conversations.all()))
        if not convos:
            return None
        best = max(convos, key=lambda c: (c.last_message_at.timestamp() if c.last_message_at else 0, c.id))
        return best.id


class ChannelIdentitySerializer(serializers.ModelSerializer):
    customer_name = serializers.CharField(
        source="customer.name",
        read_only=True,
        default="",
    )

    class Meta:
        model = ChannelIdentity
        fields = [
            "id", "customer", "customer_name",
            "platform", "external_customer_id",
            "external_account_id", "display_name",
            "identity_status", "created_at", "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]


class TicketSerializer(serializers.ModelSerializer):
    category_detail = CategorySerializer(source="category", read_only=True)

    created_by_username = serializers.CharField(
        source="created_by.username", read_only=True
    )
    assigned_to_username = serializers.CharField(
        source="assigned_to.username", read_only=True
    )

    created_by_name = serializers.SerializerMethodField()
    assigned_to_name = serializers.SerializerMethodField()
    customer_name = serializers.CharField(
        source="customer.name", read_only=True, default=""
    )
    latest_ai_intent = serializers.SerializerMethodField()
    latest_ai_sentiment = serializers.SerializerMethodField()
    latest_ai_sub_intent = serializers.SerializerMethodField()
    latest_ai_urgency = serializers.SerializerMethodField()
    conversation_id = serializers.SerializerMethodField()
    platform = serializers.SerializerMethodField()

    class Meta:
        model = Ticket
        fields = [
            "id", "title", "description", "status", "priority",
            "category", "category_detail",
            "created_by", "created_by_username", "created_by_name",
            "assigned_to", "assigned_to_username", "assigned_to_name",
            "customer", "customer_name",
            "conversation_id", "platform",
            "order_reference", "resolution_summary",
            "latest_ai_intent", "latest_ai_sentiment",
            "latest_ai_sub_intent", "latest_ai_urgency",
            "created_at", "updated_at", "closed_at",
        ]
        read_only_fields = [
            "id", "created_by", "created_at", "updated_at", "closed_at",
        ]

    def _get_primary_conversation(self, obj):
        if hasattr(obj, "_cached_primary_convo"):
            return obj._cached_primary_convo
        convos = list(obj.conversations.all())
        primary = max(convos, key=lambda c: c.id) if convos else None
        obj._cached_primary_convo = primary
        return primary

    def get_conversation_id(self, obj):
        cv = self._get_primary_conversation(obj)
        return cv.id if cv else None

    def get_platform(self, obj):
        cv = self._get_primary_conversation(obj)
        return cv.platform if cv else ""

    def _get_latest_ai(self, obj):
        if hasattr(obj, "_cached_latest_ai"):
            return obj._cached_latest_ai
        analyses = list(obj.ai_analyses.all())
        latest = max(analyses, key=lambda a: a.id) if analyses else None
        obj._cached_latest_ai = latest
        return latest

    def get_latest_ai_intent(self, obj):
        latest = self._get_latest_ai(obj)
        return latest.predicted_intent if latest else ""

    def get_latest_ai_sentiment(self, obj):
        latest = self._get_latest_ai(obj)
        return latest.sentiment if latest else ""

    def get_latest_ai_sub_intent(self, obj):
        latest = self._get_latest_ai(obj)
        if latest and isinstance(latest.raw_result, dict):
            return str(latest.raw_result.get("sub_intent") or "")
        return ""

    def get_latest_ai_urgency(self, obj):
        latest = self._get_latest_ai(obj)
        return latest.urgency if latest else ""

    def get_created_by_name(self, obj):
        return obj.created_by.get_full_name().strip() or obj.created_by.username

    def get_assigned_to_name(self, obj):
        if not obj.assigned_to:
            return ""
        return obj.assigned_to.get_full_name().strip() or obj.assigned_to.username

    def validate(self, attrs):
        request = self.context.get("request")
        user = getattr(request, "user", None)
        is_staff = bool(
            user and user.is_authenticated
            and (user.is_staff or user.is_superuser)
        )

        if not is_staff and "customer" in attrs:
            raise serializers.ValidationError({
                "customer": "Only staff can link a customer record."
            })

        if self.instance:
            self._validate_existing_ticket(attrs, user)
        else:
            attrs["status"] = Ticket.STATUS_OPEN

            if user and user.is_authenticated:
                attrs["created_by"] = user

            if not is_staff:
                attrs.pop("assigned_to", None)
                attrs.pop("resolution_summary", None)

        return attrs

    def _validate_existing_ticket(self, attrs, user):
        current = self.instance
        next_status = attrs.get("status", current.status)
        is_status_changing = next_status != current.status

        editable_fields = set(attrs) - {"status", "assigned_to"}

        if current.status == Ticket.STATUS_CLOSED and editable_fields:
            raise serializers.ValidationError(
                "Closed tickets can only receive status or assignment updates."
            )

        if current.status == Ticket.STATUS_CANCELLED:
            raise serializers.ValidationError(
                "Cancelled tickets cannot be edited."
            )

        if current.status == Ticket.STATUS_RESOLVED and is_status_changing:
            allowed = {
                Ticket.STATUS_CLOSED,
                Ticket.STATUS_IN_PROGRESS,
            }
            if next_status not in allowed:
                raise serializers.ValidationError(
                    "Resolved tickets can only be closed or moved back to in progress."
                )

        is_staff = bool(
            user and user.is_authenticated
            and (user.is_staff or user.is_superuser)
        )

        if user and user.is_authenticated and not is_staff:
            forbidden_fields = {
                "status", "assigned_to", "created_by",
                "resolution_summary",
            } & set(attrs)

            if forbidden_fields:
                raise serializers.ValidationError(
                    "Customers cannot change status, requester, "
                    "assignee or resolution fields."
                )

    def update(self, instance, validated_data):
        previous_status = instance.status
        ticket = super().update(instance, validated_data)
        ticket.mark_closed_timestamp()
        ticket.save(update_fields=["closed_at", "updated_at"])

        if previous_status != ticket.status:
            request = self.context.get("request")
            actor = getattr(request, "user", None)

            TicketHistory.objects.create(
                ticket=ticket,
                actor=(
                    actor
                    if actor and actor.is_authenticated
                    else None
                ),
                from_status=previous_status,
                to_status=ticket.status,
                event_type="status_changed",
            )

        return ticket

    def create(self, validated_data):
        ticket = super().create(validated_data)

        TicketHistory.objects.create(
            ticket=ticket,
            actor=validated_data.get("created_by"),
            from_status="",
            to_status=ticket.status,
            note="Ticket created",
            event_type="created",
        )
        return ticket


class ConversationSerializer(serializers.ModelSerializer):
    last_message_id = serializers.SerializerMethodField()
    last_message_preview = serializers.SerializerMethodField()
    last_message_direction = serializers.SerializerMethodField()

    class Meta:
        model = Conversation
        fields = [
            "id", "ticket", "channel_identity", "platform",
            "external_account_id", "external_conversation_id",
            "status", "last_message_at", "last_message_id",
            "last_message_preview", "last_message_direction",
            "created_at", "updated_at",
        ]
        read_only_fields = [
            "id", "last_message_at", "last_message_id",
            "last_message_preview", "last_message_direction",
            "created_at", "updated_at",
        ]

    def _get_latest_message(self, obj):
        if hasattr(obj, "_cached_latest_msg"):
            return obj._cached_latest_msg
        msgs = list(obj.messages.all())
        latest = max(msgs, key=lambda m: (m.created_at, m.id)) if msgs else None
        obj._cached_latest_msg = latest
        return latest

    def get_last_message_id(self, obj):
        latest = self._get_latest_message(obj)
        return latest.id if latest else None

    def get_last_message_preview(self, obj):
        from tickets.services.ai import format_message_preview
        latest = self._get_latest_message(obj)
        if not latest:
            return ""
        return format_message_preview(latest.content, direction=latest.direction, max_len=80)

    def get_last_message_direction(self, obj):
        latest = self._get_latest_message(obj)
        return latest.direction if latest else ""


class TicketMessageSerializer(serializers.ModelSerializer):
    sender_username = serializers.CharField(
        source="sender_user.username",
        read_only=True,
        default="",
    )

    class Meta:
        model = TicketMessage
        fields = [
            "id", "conversation", "external_message_id",
            "direction", "sender_type", "sender_user",
            "sender_username", "content", "message_type",
            "delivery_status", "external_created_at",
            "sent_at", "error_message", "created_at",
        ]
        read_only_fields = [
            "id", "conversation", "external_message_id",
            "direction", "sender_type", "sender_user",
            "sender_username", "delivery_status",
            "external_created_at", "sent_at",
            "error_message", "created_at",
        ]


class TicketAIAnalysisSerializer(serializers.ModelSerializer):
    predicted_category_name = serializers.CharField(
        source="predicted_category.name",
        read_only=True,
        default="",
    )
    suggested_assignee_username = serializers.CharField(
        source="suggested_assignee.username",
        read_only=True,
        default="",
    )

    class Meta:
        model = TicketAIAnalysis
        fields = [
            "id", "ticket", "source_message", "model_name",
            "predicted_category", "predicted_category_name",
            "predicted_intent", "sentiment", "urgency",
            "extracted_order_reference",
            "suggested_assignee", "suggested_assignee_username",
            "suggested_reply", "confidence_score",
            "needs_human_review", "review_status",
            "raw_result", "created_at",
        ]
        read_only_fields = fields


class CommentSerializer(serializers.ModelSerializer):
    author_username = serializers.CharField(
        source="author.username", read_only=True
    )
    author_name = serializers.SerializerMethodField()

    class Meta:
        model = Comment
        fields = [
            "id", "ticket", "author",
            "author_username", "author_name",
            "content", "is_internal",
            "created_at", "updated_at",
        ]
        read_only_fields = [
            "id", "ticket", "author",
            "created_at", "updated_at",
        ]

    def get_author_name(self, obj):
        return obj.author.get_full_name().strip() or obj.author.username

    def validate(self, attrs):
        request = self.context.get("request")
        user = getattr(request, "user", None)
        ticket = self.context.get("ticket")

        if ticket and ticket.status == Ticket.STATUS_CANCELLED:
            raise serializers.ValidationError(
                "Cancelled tickets cannot receive comments."
            )

        if ticket and ticket.status == Ticket.STATUS_CLOSED:
            raise serializers.ValidationError(
                "Closed tickets cannot receive new comments."
            )

        is_staff = bool(
            user and user.is_authenticated
            and (user.is_staff or user.is_superuser)
        )

        # Khách hàng không được tự tạo bình luận nội bộ.
        if not is_staff:
            attrs["is_internal"] = False

        if user and user.is_authenticated:
            attrs["author"] = user

        return attrs


class TicketHistorySerializer(serializers.ModelSerializer):
    actor_username = serializers.CharField(
        source="actor.username", read_only=True, default=""
    )
    actor_name = serializers.SerializerMethodField()
    from_assignee_username = serializers.CharField(
        source="from_assignee.username", read_only=True, default=""
    )
    to_assignee_username = serializers.CharField(
        source="to_assignee.username", read_only=True, default=""
    )

    class Meta:
        model = TicketHistory
        fields = [
            "id", "ticket", "actor",
            "actor_username", "actor_name",
            "from_status", "to_status",
            "from_assignee", "from_assignee_username",
            "to_assignee", "to_assignee_username",
            "event_type", "note", "created_at",
        ]
        read_only_fields = fields

    def get_actor_name(self, obj):
        if not obj.actor:
            return "System"
        return obj.actor.get_full_name().strip() or obj.actor.username
