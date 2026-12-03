
from django.conf import settings
from django.db import models
from django.utils import timezone


class Category(models.Model):
    name = models.CharField(max_length=100, unique=True)
    description = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]
        verbose_name = "Category"
        verbose_name_plural = "Categories"

    def __str__(self):
        return self.name


class Customer(models.Model):
    name = models.CharField(max_length=200)
    phone = models.CharField(max_length=30, blank=True)
    email = models.EmailField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class ChannelIdentity(models.Model):
    PLATFORM_CHOICES = [
        ("facebook", "Facebook"),
        ("zalo", "Zalo"),
        ("shopee", "Shopee"),
        ("tiktok_shop", "TikTok Shop"),
        ("instagram", "Instagram"),
        ("telegram", "Telegram"),
        ("website", "Website"),
        ("other", "Other"),
    ]

    IDENTITY_STATUS_CHOICES = [
        ("unverified", "Unverified"),
        ("verified", "Verified"),
    ]

    customer = models.ForeignKey(
        Customer,
        on_delete=models.SET_NULL,
        related_name="channel_identities",
        null=True,
        blank=True,
    )
    platform = models.CharField(max_length=30, choices=PLATFORM_CHOICES)
    external_customer_id = models.CharField(max_length=255)
    external_account_id = models.CharField(max_length=255)
    display_name = models.CharField(max_length=255, blank=True)
    identity_status = models.CharField(
        max_length=20,
        choices=IDENTITY_STATUS_CHOICES,
        default="unverified",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=[
                    "platform",
                    "external_account_id",
                    "external_customer_id",
                ],
                name="unique_channel_customer_identity",
            )
        ]

    def __str__(self):
        return f"{self.platform}: {self.external_customer_id}"


class Ticket(models.Model):
    STATUS_OPEN = "open"
    STATUS_IN_PROGRESS = "in_progress"
    STATUS_RESOLVED = "resolved"
    STATUS_CLOSED = "closed"
    STATUS_CANCELLED = "cancelled"

    STATUS_CHOICES = [
        (STATUS_OPEN, "Open"),
        (STATUS_IN_PROGRESS, "In progress"),
        (STATUS_RESOLVED, "Resolved"),
        (STATUS_CLOSED, "Closed"),
        (STATUS_CANCELLED, "Cancelled"),
    ]

    PRIORITY_LOW = "low"
    PRIORITY_MEDIUM = "medium"
    PRIORITY_HIGH = "high"
    PRIORITY_CRITICAL = "critical"

    PRIORITY_CHOICES = [
        (PRIORITY_LOW, "Low"),
        (PRIORITY_MEDIUM, "Medium"),
        (PRIORITY_HIGH, "High"),
        (PRIORITY_CRITICAL, "Critical"),
    ]

    title = models.CharField(max_length=200)
    description = models.TextField()

    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default=STATUS_OPEN,
    )
    priority = models.CharField(
        max_length=20,
        choices=PRIORITY_CHOICES,
        default=PRIORITY_MEDIUM,
    )

    category = models.ForeignKey(
        Category,
        on_delete=models.PROTECT,
        related_name="tickets",
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="created_tickets",
    )
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="assigned_tickets",
        null=True,
        blank=True,
    )

    customer = models.ForeignKey(
        Customer,
        on_delete=models.SET_NULL,
        related_name="tickets",
        null=True,
        blank=True,
    )
    order_reference = models.CharField(max_length=100, blank=True)
    resolution_summary = models.TextField(blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    closed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Ticket"
        verbose_name_plural = "Tickets"

    def __str__(self):
        return f"#{self.id} - {self.title}"

    def mark_closed_timestamp(self):
        if self.status == self.STATUS_CLOSED and self.closed_at is None:
            self.closed_at = timezone.now()
        elif self.status != self.STATUS_CLOSED and self.closed_at is not None:
            self.closed_at = None


class Conversation(models.Model):
    STATUS_OPEN = "open"
    STATUS_CLOSED = "closed"

    ticket = models.ForeignKey(
        Ticket,
        on_delete=models.CASCADE,
        related_name="conversations",
    )
    channel_identity = models.ForeignKey(
        ChannelIdentity,
        on_delete=models.SET_NULL,
        related_name="conversations",
        null=True,
        blank=True,
    )

    # Store platform and account context on the conversation itself.
    # This allows routing even when customer identity is not yet verified.
    platform = models.CharField(max_length=30, choices=ChannelIdentity.PLATFORM_CHOICES)
    external_account_id = models.CharField(max_length=255)
    external_conversation_id = models.CharField(max_length=255)

    status = models.CharField(
        max_length=20,
        choices=[
            (STATUS_OPEN, "Open"),
            (STATUS_CLOSED, "Closed"),
        ],
        default=STATUS_OPEN,
    )
    last_message_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=[
                    "platform",
                    "external_account_id",
                    "external_conversation_id",
                ],
                name="unique_external_conversation",
            )
        ]
        ordering = ["-last_message_at", "-created_at"]

    def __str__(self):
        return f"{self.platform} conversation #{self.id}"


class TicketMessage(models.Model):
    DIRECTION_INBOUND = "inbound"
    DIRECTION_OUTBOUND = "outbound"

    SENDER_CUSTOMER = "customer"
    SENDER_AGENT = "agent"
    SENDER_SYSTEM = "system"

    DELIVERY_PENDING = "pending"
    DELIVERY_SENT = "sent"
    DELIVERY_FAILED = "failed"
    DELIVERY_RECEIVED = "received"

    conversation = models.ForeignKey(
        Conversation,
        on_delete=models.CASCADE,
        related_name="messages",
    )
    external_message_id = models.CharField(max_length=255, blank=True)
    direction = models.CharField(
        max_length=10,
        choices=[
            (DIRECTION_INBOUND, "Inbound"),
            (DIRECTION_OUTBOUND, "Outbound"),
        ],
    )
    sender_type = models.CharField(
        max_length=20,
        choices=[
            (SENDER_CUSTOMER, "Customer"),
            (SENDER_AGENT, "Agent"),
            (SENDER_SYSTEM, "System"),
        ],
    )
    sender_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="ticket_messages",
        null=True,
        blank=True,
    )
    content = models.TextField(blank=True)
    message_type = models.CharField(max_length=20, default="text")
    delivery_status = models.CharField(
        max_length=20,

        choices=[
            (DELIVERY_PENDING, "Pending"),
            (DELIVERY_SENT, "Sent"),
            (DELIVERY_FAILED, "Failed"),
            (DELIVERY_RECEIVED, "Received"),
        ],

        default=DELIVERY_PENDING,
    )
    external_created_at = models.DateTimeField(null=True, blank=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    error_message = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["conversation", "external_message_id"],
                condition=~models.Q(external_message_id=""),
                name="uniq_ext_msg_per_conversation",
            ),
        ]

    def __str__(self):
        return f"{self.direction} message #{self.id}"


class TicketAIAnalysis(models.Model):
    REVIEW_PENDING = "pending"
    REVIEW_APPROVED = "approved"
    REVIEW_REJECTED = "rejected"

    ticket = models.ForeignKey(
        Ticket,
        on_delete=models.CASCADE,
        related_name="ai_analyses",
    )
    source_message = models.ForeignKey(
        TicketMessage,
        on_delete=models.SET_NULL,
        related_name="ai_analyses",
        null=True,
        blank=True,
    )
    model_name = models.CharField(max_length=100, blank=True)
    predicted_category = models.ForeignKey(
        Category,
        on_delete=models.SET_NULL,
        related_name="ai_analyses",
        null=True,
        blank=True,
    )
    predicted_intent = models.CharField(max_length=100, blank=True)
    sentiment = models.CharField(max_length=30, blank=True)
    urgency = models.CharField(max_length=30, blank=True)
    extracted_order_reference = models.CharField(max_length=100, blank=True)
    suggested_assignee = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="suggested_ticket_assignments",
        null=True,
        blank=True,
    )
    suggested_reply = models.TextField(blank=True)
    confidence_score = models.FloatField(null=True, blank=True)
    needs_human_review = models.BooleanField(default=True)
    review_status = models.CharField(
        max_length=20,
        choices=[
            (REVIEW_PENDING, "Pending"),
            (REVIEW_APPROVED, "Approved"),
            (REVIEW_REJECTED, "Rejected"),
        ],
        default=REVIEW_PENDING,
    )
    raw_result = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"AI analysis for ticket #{self.ticket_id}"


class Comment(models.Model):
    ticket = models.ForeignKey(
        Ticket,
        on_delete=models.CASCADE,
        related_name="comments",
    )
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="comments",
    )
    content = models.TextField()
    is_internal = models.BooleanField(
        default=True,
        help_text="True means internal note; False means customer-visible comment.",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["created_at"]
        verbose_name = "Comment"
        verbose_name_plural = "Comments"

    def __str__(self):
        return f"Comment by {self.author} on ticket #{self.ticket_id}"


class TicketHistory(models.Model):
    ticket = models.ForeignKey(
        Ticket,
        on_delete=models.CASCADE,
        related_name="history",
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="ticket_history_entries",
        null=True,
        blank=True,
    )

    from_status = models.CharField(max_length=20, blank=True)
    to_status = models.CharField(max_length=20)
    from_assignee = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="ticket_history_from_assignments",
        null=True,
        blank=True,
    )
    to_assignee = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="ticket_history_to_assignments",
        null=True,
        blank=True,
    )
    event_type = models.CharField(max_length=50, default="status_changed")
    note = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]
        verbose_name = "Ticket history"
        verbose_name_plural = "Ticket history"

    def __str__(self):
        return (
            f"Ticket #{self.ticket_id}: "
            f"{self.from_status or 'created'} -> {self.to_status}"
        )
