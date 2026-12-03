import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { loginUser } from "../services/api";

function formatError(error) {
  if (error instanceof TypeError) {
    return "Không thể kết nối đến máy chủ hệ thống. Vui lòng kiểm tra kết nối mạng.";
  }
  if (!error?.data) return "Đăng nhập không thành công. Vui lòng kiểm tra lại.";
  if (error.data.detail) return error.data.detail;
  const firstField = Object.values(error.data)[0];
  return Array.isArray(firstField) ? firstField[0] : "Đăng nhập không thành công.";
}

function LoginPage() {
  const navigate = useNavigate();
  const [formData, setFormData] = useState({
    usernameOrEmail: "",
    password: "",
  });
  const [error, setError] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);

  return (
    <div className="login-screen-wrapper">
      <div className="login-box-container">
        {/* Left Side: Brand Visual Panel */}
        <div className="login-brand-side">
          <div className="login-brand-header">
            <img
              src="/migcool-logo.jpg"
              alt="Migcool Logo"
              style={{
                width: "44px",
                height: "44px",
                borderRadius: "10px",
                objectFit: "cover",
                border: "1px solid rgba(255,255,255,0.18)",
                flexShrink: 0,
              }}
            />
            <div className="login-brand-name">
              <strong>Migcool Omnichannel</strong>
              <span>AI-Powered Customer Support</span>
            </div>
          </div>

          <div className="login-brand-hero">
            <h2>Trung tâm hội thoại đa kênh tích hợp AI Copilot</h2>
            <p>
              Hệ thống gom toàn bộ tin nhắn từ Facebook Messenger, Instagram,
              Shopee và Telegram về một nơi duy nhất. Phân tích ý định khách hàng,
              đánh giá cảm xúc bằng AI và hỗ trợ phản hồi 2 chiều tức thì.
            </p>

            <div className="login-features-list">
              <div className="login-feat-item">
                <i className="fa-solid fa-circle-check" />
                <span>Kết nối 2 chiều trực tiếp Facebook, Instagram, Shopee & Telegram</span>
              </div>
              <div className="login-feat-item">
                <i className="fa-solid fa-wand-magic-sparkles" />
                <span>AI Gemini phân tích ý định (Intent), cảm xúc & gợi ý phản hồi</span>
              </div>
              <div className="login-feat-item">
                <i className="fa-solid fa-shield-halved" />
                <span>Phân quyền rõ ràng giữa Quản trị viên (Admin) & Nhân viên CSKH</span>
              </div>
              <div className="login-feat-item">
                <i className="fa-solid fa-id-card-clip" />
                <span>Hồ sơ khách hàng 360° & bảng điều khiển phân tích thời gian thực</span>
              </div>
            </div>
          </div>

          <div className="login-brand-footer">
            <span>© 2026 Migcool Omnichannel Ecosystem · All rights reserved</span>
          </div>
        </div>

        {/* Right Side: Clean Login Form */}
        <div className="login-form-side">
          <div className="login-form-inner">
            <div className="login-form-title">
              <h3>Đăng nhập bàn làm việc</h3>
              <p>Dành cho Quản trị viên (Admin) và Nhân viên CSKH</p>
            </div>

            <form
              onSubmit={async (event) => {
                event.preventDefault();
                if (!formData.usernameOrEmail.trim() || !formData.password.trim()) {
                  setError("Vui lòng nhập tài khoản và mật khẩu.");
                  return;
                }
                setIsSubmitting(true);
                setError("");
                try {
                  await loginUser(formData);
                  navigate("/dashboard");
                } catch (requestError) {
                  setError(formatError(requestError));
                } finally {
                  setIsSubmitting(false);
                }
              }}
            >
              <div style={{ display: "flex", flexDirection: "column", gap: "16px" }}>
                <label>
                  <span>Tài khoản hoặc Email</span>
                  <div className="input-with-icon">
                    <i className="fa-solid fa-user" />
                    <input
                      type="text"
                      placeholder="Nhập tên đăng nhập hoặc email..."
                      value={formData.usernameOrEmail}
                      autoComplete="username"
                      onChange={(e) =>
                        setFormData((prev) => ({
                          ...prev,
                          usernameOrEmail: e.target.value,
                        }))
                      }
                      required
                    />
                  </div>
                </label>

                <label>
                  <span>Mật khẩu</span>
                  <div className="input-with-icon">
                    <i className="fa-solid fa-lock" />
                    <input
                      type="password"
                      placeholder="••••••••"
                      value={formData.password}
                      autoComplete="current-password"
                      onChange={(e) =>
                        setFormData((prev) => ({
                          ...prev,
                          password: e.target.value,
                        }))
                      }
                      required
                    />
                  </div>
                </label>

                {error ? <div className="form-error">{error}</div> : null}

                <button
                  type="submit"
                  className="btn btn-primary"
                  style={{ width: "100%", padding: "12px", marginTop: "6px", fontSize: "0.92rem", fontWeight: 600 }}
                  disabled={isSubmitting}
                >
                  <i className="fa-solid fa-arrow-right-to-bracket" />
                  <span>{isSubmitting ? "Đang xác thực..." : "Đăng nhập ngay"}</span>
                </button>
              </div>
            </form>
          </div>
        </div>
      </div>
    </div>
  );
}

export default LoginPage;
