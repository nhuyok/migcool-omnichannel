
from django.contrib import admin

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


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ["id", "name", "created_at", "updated_at"]
    search_fields = ["name"]


@admin.register(Customer)
class CustomerAdmin(admin.ModelAdmin):
    list_display = ["id", "name", "phone", "email", "created_at"]
    search_fields = ["name", "phone", "email"]
    list_filter = ["created_at"]


@admin.register(ChannelIdentity)
class ChannelIdentityAdmin(admin.ModelAdmin):
    list_display = [
        "id",
        "platform",
        "external_account_id",
        "external_customer_id",
        "display_name",
        "customer",
        "identity_status",
    ]
    list_filter = ["platform", "identity_status"]
    search_fields = [
        "external_customer_id",
        "external_account_id",
        "display_name",
    ]
    list_select_related = ["customer"]


@admin.register(Ticket)
class TicketAdmin(admin.ModelAdmin):
    list_display = [
        "id",
        "title",
        "status",
        "priority",
        "category",
        "customer",
        "created_by",
        "assigned_to",
        "created_at",
        "closed_at",
    ]
    list_filter = [
        "status",
        "priority",
        "category",
        "created_at",
    ]
    search_fields = [
        "title",
        "description",
        "order_reference",
        "customer__name",
    ]
    list_select_related = [
        "category",
        "customer",
        "created_by",
        "assigned_to",
    ]


@admin.register(Conversation)
class ConversationAdmin(admin.ModelAdmin):
    list_display = [
        "id",
        "ticket",
        "platform",
        "external_account_id",
        "external_conversation_id",
        "channel_identity",
        "status",
        "last_message_at",
    ]
    list_filter = ["platform", "status"]
    search_fields = [
        "external_conversation_id",
        "external_account_id",
        "ticket__title",
    ]
    list_select_related = ["ticket", "channel_identity"]


@admin.register(TicketMessage)
class TicketMessageAdmin(admin.ModelAdmin):
    list_display = [
        "id",
        "conversation",
        "direction",
        "sender_type",
        "message_type",
        "delivery_status",
        "sent_at",
        "created_at",
    ]
    list_filter = [
        "direction",
        "sender_type",
        "message_type",
        "delivery_status",
        "created_at",
    ]
    search_fields = [
        "content",
        "external_message_id",
        "conversation__external_conversation_id",
    ]
    list_select_related = ["conversation", "sender_user"]
    readonly_fields = ["created_at"]


@admin.register(TicketAIAnalysis)
class TicketAIAnalysisAdmin(admin.ModelAdmin):
    list_display = [
        "id",
        "ticket",
        "model_name",
        "predicted_intent",
        "sentiment",
        "urgency",
        "confidence_score",
        "needs_human_review",
        "review_status",
        "created_at",
    ]
    list_filter = [
        "sentiment",
        "urgency",
        "needs_human_review",
        "review_status",
        "created_at",
    ]
    search_fields = [
        "ticket__title",
        "predicted_intent",
        "extracted_order_reference",
    ]
    list_select_related = ["ticket", "predicted_category", "source_message"]


@admin.register(Comment)
class CommentAdmin(admin.ModelAdmin):
    list_display = [
        "id",
        "ticket",
        "author",
        "is_internal",
        "created_at",
    ]
    list_filter = ["is_internal", "created_at"]
    search_fields = ["content", "ticket__title"]
    list_select_related = ["ticket", "author"]


@admin.register(TicketHistory)
class TicketHistoryAdmin(admin.ModelAdmin):
    list_display = [
        "id",
        "ticket",
        "actor",
        "event_type",
        "from_status",
        "to_status",
        "from_assignee",
        "to_assignee",
        "created_at",
    ]
    list_filter = ["event_type", "to_status", "created_at"]
    search_fields = ["note", "ticket__title"]
    list_select_related = [
        "ticket",
        "actor",
        "from_assignee",
        "to_assignee",
    ]
