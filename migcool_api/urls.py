from django.contrib import admin
from django.http import HttpResponse
from django.urls import include, path
from django.views.generic import RedirectView


def privacy_policy_view(request):
    html = """<!DOCTYPE html>
<html lang="vi">
<head><meta charset="utf-8"><title>Chính sách quyền riêng tư - Migcool Omnichannel</title></head>
<body style="font-family: Arial, sans-serif; max-width: 760px; margin: 40px auto; line-height: 1.6; padding: 0 16px;">
  <h1>Chính sách quyền riêng tư &amp; Xóa dữ liệu — Migcool Omnichannel</h1>
  <p>Migcool Omnichannel là hệ thống chăm sóc khách hàng đa kênh. Chúng tôi chỉ thu thập nội dung tin nhắn và tên hiển thị do khách hàng chủ động gửi tới trang chính thức của Migcool trên Facebook Messenger, Instagram, Shopee và Telegram nhằm mục đích hỗ trợ đơn hàng và giải đáp thắc mắc.</p>
  <h2>Cam kết bảo mật</h2>
  <p>Dữ liệu khách hàng chỉ được sử dụng nội bộ cho hoạt động chăm sóc khách hàng và không được bán hay chia sẻ cho bên thứ ba.</p>
  <h2>Yêu cầu xóa dữ liệu</h2>
  <p>Khách hàng có thể yêu cầu xóa toàn bộ lịch sử hội thoại và thông tin liên hệ bằng cách gửi email về địa chỉ hỗ trợ của Migcool hoặc nhắn trực tiếp vào kênh hỗ trợ chính thức.</p>
</body>
</html>"""
    return HttpResponse(html, content_type="text/html; charset=utf-8")


urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/", include("users.urls")),
    path("api/", include("tickets.urls")),
    path("privacy-policy/", privacy_policy_view, name="privacy-policy"),
    path("privacy-policy", privacy_policy_view, name="privacy-policy-noslash"),
    path("", RedirectView.as_view(url="/api/", permanent=False)),
]
