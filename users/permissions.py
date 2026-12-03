from rest_framework import permissions


class IsAdminOnly(permissions.BasePermission):
    """Chỉ Quản trị viên (Admin / is_superuser) mới có quyền."""

    message = "Chỉ Quản trị viên (Admin) mới có quyền thực hiện thao tác này."

    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and request.user.is_superuser
        )


class IsAdminOrAgent(permissions.BasePermission):
    """Quản trị viên (Admin) hoặc Nhân viên CSKH (Agent / is_staff)."""

    message = "Bạn cần đăng nhập bằng tài khoản Quản trị viên hoặc Nhân viên CSKH."

    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and (request.user.is_staff or request.user.is_superuser)
        )
