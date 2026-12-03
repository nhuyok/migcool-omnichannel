from django.contrib.auth import authenticate, get_user_model
from django.shortcuts import get_object_or_404
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from .permissions import IsAdminOnly, IsAdminOrAgent
from .serializers import (
    AdminUserCreateSerializer,
    AdminUserUpdateSerializer,
    AuthUserSerializer,
    LoginSerializer,
    UserSerializer,
)

User = get_user_model()


class LoginAPIView(APIView):
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        serializer = LoginSerializer(data=request.data)

        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        username_or_email = serializer.validated_data["username_or_email"].strip()
        password = serializer.validated_data["password"]

        # Cho phép đăng nhập linh hoạt bằng cả username hoặc email
        lookup_username = username_or_email
        if "@" in username_or_email:
            matched_user = User.objects.filter(email__iexact=username_or_email).first()
            if matched_user:
                lookup_username = matched_user.username

        # Kiểm tra tài khoản có bị khóa không
        existing = User.objects.filter(username__iexact=lookup_username).first()
        if existing and not existing.is_active:
            return Response(
                {"detail": "Tài khoản này đã bị quản trị viên tạm khóa."},
                status=status.HTTP_403_FORBIDDEN,
            )

        user = authenticate(
            request=request,
            username=lookup_username,
            password=password,
        )

        if user is None:
            return Response(
                {"detail": "Tài khoản hoặc mật khẩu không chính xác."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if not (user.is_staff or user.is_superuser):
            return Response(
                {"detail": "Tài khoản không có quyền truy cập bàn làm việc CSKH/Admin."},
                status=status.HTTP_403_FORBIDDEN,
            )

        return Response(AuthUserSerializer(user).data, status=status.HTTP_200_OK)


class UserListCreateAPIView(APIView):
    def get_permissions(self):
        if self.request.method == "POST":
            return [IsAdminOnly()]
        return [IsAdminOrAgent()]

    def get(self, request):
        # Chỉ hiển thị tài khoản nội bộ (Admin & Nhân viên CSKH) trừ khi là Admin muốn xem tất cả
        qs = User.objects.filter(is_staff=True) | User.objects.filter(is_superuser=True)
        users = qs.distinct().order_by("-is_superuser", "date_joined")
        serializer = UserSerializer(users, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def post(self, request):
        serializer = AdminUserCreateSerializer(data=request.data)
        if serializer.is_valid():
            user = serializer.save()
            return Response(UserSerializer(user).data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class UserDetailAPIView(APIView):
    permission_classes = [IsAdminOnly]

    def patch(self, request, pk):
        target = get_object_or_404(User, pk=pk)
        if target.id == request.user.id:
            if request.data.get("is_active") is False or request.data.get("role") == "agent":
                return Response(
                    {"detail": "Bạn không thể tự hạ quyền hoặc tự khóa tài khoản của chính mình."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        serializer = AdminUserUpdateSerializer(target, data=request.data, partial=True)
        if serializer.is_valid():
            updated = serializer.save()
            return Response(UserSerializer(updated).data, status=status.HTTP_200_OK)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    def delete(self, request, pk):
        target = get_object_or_404(User, pk=pk)
        if target.id == request.user.id:
            return Response(
                {"detail": "Bạn không thể tự xóa tài khoản đang đăng nhập."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        target.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
