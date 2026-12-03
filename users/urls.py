from django.urls import path

from .views import (
    LoginAPIView,
    UserDetailAPIView,
    UserListCreateAPIView,
)


urlpatterns = [
    path("auth/login/", LoginAPIView.as_view(), name="auth-login"),
    path("users/", UserListCreateAPIView.as_view(), name="user-list-create"),
    path("users/<int:pk>/", UserDetailAPIView.as_view(), name="user-detail"),
]
