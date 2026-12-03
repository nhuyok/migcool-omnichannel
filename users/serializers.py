from django.contrib.auth import get_user_model
from rest_framework import serializers
from rest_framework.authtoken.models import Token


User = get_user_model()


class UserSerializer(serializers.ModelSerializer):
    name = serializers.SerializerMethodField()
    role = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            "id",
            "username",
            "email",
            "first_name",
            "last_name",
            "name",
            "role",
            "is_staff",
            "is_superuser",
            "is_active",
            "date_joined",
        ]

    def get_name(self, obj):
        full_name = obj.get_full_name().strip()
        return full_name or obj.username

    def get_role(self, obj):
        if obj.is_superuser:
            return "admin"
        if obj.is_staff:
            return "agent"
        return "customer"


class AdminUserCreateSerializer(serializers.Serializer):
    """Serializer dành riêng cho Admin tạo tài khoản Quản trị viên hoặc Nhân viên CSKH."""

    ROLE_CHOICES = [
        ("admin", "Quản trị viên (Admin)"),
        ("agent", "Nhân viên CSKH (Agent)"),
    ]

    name = serializers.CharField(max_length=150)
    username = serializers.CharField(max_length=150, required=False, allow_blank=True)
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, min_length=6)
    role = serializers.ChoiceField(choices=ROLE_CHOICES, default="agent")

    def validate_email(self, value):
        email = value.strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise serializers.ValidationError("Email này đã tồn tại trong hệ thống.")
        return email

    def validate_username(self, value):
        uname = (value or "").strip()
        if uname and User.objects.filter(username__iexact=uname).exists():
            raise serializers.ValidationError("Tên đăng nhập này đã tồn tại.")
        return uname

    def create(self, validated_data):
        name = validated_data["name"].strip()
        email = validated_data["email"]
        username = (validated_data.get("username") or "").strip() or email
        if User.objects.filter(username__iexact=username).exists():
            raise serializers.ValidationError({"username": ["Tên đăng nhập này đã tồn tại."]})
        password = validated_data["password"]
        role = validated_data.get("role", "agent")

        name_parts = name.split(maxsplit=1)
        first_name = name_parts[0] if name_parts else ""
        last_name = name_parts[1] if len(name_parts) > 1 else ""

        user = User.objects.create_user(
            username=username,
            email=email,
            first_name=first_name,
            last_name=last_name,
            password=password,
        )
        if role == "admin":
            user.is_staff = True
            user.is_superuser = True
        else:
            user.is_staff = True
            user.is_superuser = False
        user.is_active = True
        user.save(update_fields=["is_staff", "is_superuser", "is_active"])
        return user


class AdminUserUpdateSerializer(serializers.Serializer):
    """Serializer dành riêng cho Admin cập nhật vai trò / trạng thái / mật khẩu nhân sự."""

    name = serializers.CharField(max_length=150, required=False)
    role = serializers.ChoiceField(choices=[("admin", "Admin"), ("agent", "Agent")], required=False)
    is_active = serializers.BooleanField(required=False)
    password = serializers.CharField(write_only=True, min_length=6, required=False, allow_blank=True)

    def update(self, instance, validated_data):
        if "name" in validated_data:
            name = validated_data["name"].strip()
            parts = name.split(maxsplit=1)
            instance.first_name = parts[0] if parts else ""
            instance.last_name = parts[1] if len(parts) > 1 else ""

        if "role" in validated_data:
            role = validated_data["role"]
            if role == "admin":
                instance.is_staff = True
                instance.is_superuser = True
            else:
                instance.is_staff = True
                instance.is_superuser = False

        if "is_active" in validated_data:
            instance.is_active = validated_data["is_active"]

        new_password = (validated_data.get("password") or "").strip()
        if new_password:
            instance.set_password(new_password)

        instance.save()
        return instance


class AuthUserSerializer(UserSerializer):
    token = serializers.SerializerMethodField()

    class Meta(UserSerializer.Meta):
        fields = UserSerializer.Meta.fields + ["token"]

    def get_token(self, obj):
        token, _ = Token.objects.get_or_create(user=obj)
        return token.key


class LoginSerializer(serializers.Serializer):
    username_or_email = serializers.CharField(max_length=150)
    password = serializers.CharField(write_only=True)
