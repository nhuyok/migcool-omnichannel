from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    CategoryViewSet,
    ChannelIdentityViewSet,
    ConversationViewSet,
    CustomerViewSet,
    FacebookWebhookAPIView,
    InstagramWebhookAPIView,
    TelegramWebhookAPIView,
    TicketAIAnalysisViewSet,
    TicketCommentListCreateView,
    TicketViewSet,
)

router = DefaultRouter()

router.register(r"tickets", TicketViewSet, basename="ticket")
router.register(r"categories", CategoryViewSet, basename="category")
router.register(r"customers", CustomerViewSet, basename="customer")
router.register(
    r"channel-identities",
    ChannelIdentityViewSet,
    basename="channel-identity",
)
router.register(
    r"conversations",
    ConversationViewSet,
    basename="conversation",
)
router.register(
    r"ticket-ai-analyses",
    TicketAIAnalysisViewSet,
    basename="ticket-ai-analysis",
)

urlpatterns = [
    path("", include(router.urls)),
    path(
        "tickets/<int:ticket_id>/comments/",
        TicketCommentListCreateView.as_view(),
        name="ticket-comments",
    ),
    path(
        "webhooks/telegram/",
        TelegramWebhookAPIView.as_view(),
        name="telegram-webhook",
    ),
    path(
        "webhooks/facebook/",
        FacebookWebhookAPIView.as_view(),
        name="facebook-webhook",
    ),
    path(
        "webhooks/facebook",
        FacebookWebhookAPIView.as_view(),
        name="facebook-webhook-noslash",
    ),
    path(
        "webhooks/instagram/",
        InstagramWebhookAPIView.as_view(),
        name="instagram-webhook",
    ),
    path(
        "webhooks/instagram",
        InstagramWebhookAPIView.as_view(),
        name="instagram-webhook-noslash",
    ),
]
