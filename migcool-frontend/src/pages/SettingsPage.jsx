import { useCallback, useEffect, useState } from "react";
import PageState from "../components/PageState";
import {
  createUser,
  deleteUser,
  getCurrentUser,
  getUsers,
  isAdminUser,
  updateUser,
} from "../services/api";

function formatError(error) {
  if (!error?.data) {
    return "Không thể xử lý yêu cầu lúc này.";
  }
  if (error.data.detail) {
    return error.data.detail;
  }
  const firstField = Object.values(error.data)[0];
  return Array.isArray(firstField)
    ? firstField[0]
    : "Không thể xử lý yêu cầu lúc này.";
}

function SettingsPage() {
  const currentUser = getCurrentUser();
  const isAdmin = isAdminUser(currentUser);

  const [users, setUsers] = useState([]);
  const [error, setError] = useState("");
  const [successMsg, setSuccessMsg] = useState("");
  const [isLoadingUsers, setIsLoadingUsers] = useState(true);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [busyUserId, setBusyUserId] = useState(null);
  const [formData, setFormData] = useState({
    role: "agent",
    name: "",
    username: "",
    email: "",
    password: "",
  });

  const loadUsers = useCallback(async function loadUsers() {
    setIsLoadingUsers(true);
    try {
      const data = await getUsers();
      setUsers(Array.isArray(data) ? data : data.results || []);
    } catch {
      setError("Không thể tải danh sách nhân sự từ hệ thống.");
    } finally {
      setIsLoadingUsers(false);
    }
  }, []);

  useEffect(() => {
    loadUsers();
  }, [loadUsers]);

  const handleToggleRole = async (u) => {
    const nextRole = u.is_superuser || u.role === "admin" ? "agent" : "admin";
    const label = nextRole === "admin" ? "Quản trị viên (Admin)" : "Nhân viên CSKH";
    if (!window.confirm(`Đổi quyền tài khoản "${u.name || u.username}" sang ${label}?`)) {
      return;
    }
    setBusyUserId(u.id);
    setError("");
    setSuccessMsg("");
    try {
      await updateUser(u.id, { role: nextRole });
      setSuccessMsg(`Đã cập nhật quyền cho "${u.name || u.username}" thành ${label}.`);
      await loadUsers();
    } catch (err) {
      setError(formatError(err));
    } finally {
      setBusyUserId(null);
    }
  };

  const handleToggleActive = async (u) => {
    const nextActive = !u.is_active;
    const actionLabel = nextActive ? "mở khóa" : "tạm khóa";
    if (!window.confirm(`Xác nhận ${actionLabel} tài khoản "${u.name || u.username}"?`)) {
      return;
    }
    setBusyUserId(u.id);
    setError("");
    setSuccessMsg("");
    try {
      await updateUser(u.id, { is_active: nextActive });
      setSuccessMsg(`Đã ${actionLabel} tài khoản "${u.name || u.username}".`);
      await loadUsers();
    } catch (err) {
      setError(formatError(err));
    } finally {
      setBusyUserId(null);
    }
  };

  const handleDeleteUser = async (u) => {
    if (!window.confirm(`Bạn chắc chắn muốn XÓA vĩnh viễn tài khoản "${u.name || u.username}"?`)) {
      return;
    }
    setBusyUserId(u.id);
    setError("");
    setSuccessMsg("");
    try {
      await deleteUser(u.id);
      setSuccessMsg(`Đã xóa tài khoản "${u.name || u.username}".`);
      await loadUsers();
    } catch (err) {
      setError(formatError(err));
    } finally {
      setBusyUserId(null);
    }
  };

  return (
    <div className="page-section anim-in">
      <div className="page-title-row">
        <div>
          <h2>Cài đặt & Phân quyền nhân sự</h2>
          <p>Quản lý tài khoản Quản trị viên (Admin) và Nhân viên CSKH với quyền hạn tách biệt.</p>
        </div>
      </div>

      <div style={{ display: "flex", flexDirection: "column", gap: "20px" }}>
        {/* Bảng mô tả phân quyền RBAC */}
        <div
          style={{
            display: "grid",
            gridTemplateColumns: "repeat(auto-fit, minmax(280px, 1fr))",
            gap: "14px",
          }}
        >
          <div className="gc" style={{ borderColor: "rgba(245, 158, 11, 0.3)" }}>
            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: "10px" }}>
              <span style={{ display: "inline-flex", alignItems: "center", gap: "8px", fontWeight: 700, color: "#FBBF24", fontSize: ".9rem" }}>
                <i className="fa-solid fa-shield-halved" /> Quản trị viên (Admin)
              </span>
              {isAdmin && <span className="pill pill-open">Quyền hiện tại của bạn</span>}
            </div>
            <ul style={{ margin: 0, paddingLeft: "18px", color: "var(--text-muted)", fontSize: ".78rem", lineHeight: 1.7 }}>
              <li>Toàn bộ quyền trực chat, trả lời 2 chiều & xử lý Ticket của CSKH</li>
              <li><strong>Tạo mới, đổi vai trò, khóa hoặc xóa</strong> tài khoản nhân sự</li>
              <li><strong>Xóa Ticket & xóa hồ sơ khách hàng</strong> không hợp lệ</li>
              <li>Quản lý toàn bộ cấu hình & danh mục hệ thống</li>
            </ul>
          </div>

          <div className="gc" style={{ borderColor: "rgba(59, 130, 246, 0.3)" }}>
            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: "10px" }}>
              <span style={{ display: "inline-flex", alignItems: "center", gap: "8px", fontWeight: 700, color: "#60A5FA", fontSize: ".9rem" }}>
                <i className="fa-solid fa-headset" /> Nhân viên CSKH (Agent)
              </span>
              {!isAdmin && <span className="pill pill-progress">Quyền hiện tại của bạn</span>}
            </div>
            <ul style={{ margin: 0, paddingLeft: "18px", color: "var(--text-muted)", fontSize: ".78rem", lineHeight: 1.7 }}>
              <li>Xem Dashboard tổng quan, Hộp thư đến & Danh bạ khách hàng</li>
              <li>Tiếp nhận hội thoại đa kênh, xem gợi ý AI & nhắn trả lời khách</li>
              <li>Cập nhật trạng thái xử lý Ticket (Chưa xử lý / Đang xử lý / Đã xử lý)</li>
              <li style={{ color: "var(--text-dim)" }}>Không có quyền tạo/xóa tài khoản hoặc xóa Ticket</li>
            </ul>
          </div>
        </div>

        {/* Thông báo dành riêng cho Nhân viên CSKH */}
        {!isAdmin && (
          <div
            className="gc"
            style={{
              background: "rgba(59, 130, 246, 0.08)",
              borderColor: "rgba(59, 130, 246, 0.3)",
              display: "flex",
              alignItems: "center",
              gap: "12px",
              fontSize: ".82rem",
              color: "var(--text-muted)",
            }}
          >
            <i className="fa-solid fa-lock" style={{ color: "#60A5FA", fontSize: "1.1rem" }} />
            <span>
              Bạn đang đăng nhập với vai trò <strong style={{ color: "var(--text)" }}>Nhân viên CSKH</strong>.
              Vui lòng liên hệ <strong style={{ color: "#FBBF24" }}>Quản trị viên (Admin)</strong> nếu cần cấp mới hoặc thay đổi quyền tài khoản.
            </span>
          </div>
        )}

        {/* Form tạo tài khoản mới — CHỈ HIỆN CHO ADMIN */}
        {isAdmin && (
          <div className="gc">
            <div className="panel-card-header">
              <h3>Tạo tài khoản nhân sự mới</h3>
              <span style={{ fontSize: ".72rem", color: "#FBBF24" }}>
                <i className="fa-solid fa-shield-halved" /> Quyền Admin
              </span>
            </div>

            <form
              onSubmit={async (event) => {
                event.preventDefault();
                if (
                  !formData.name.trim() ||
                  !formData.email.trim() ||
                  !formData.password.trim()
                ) {
                  setError("Vui lòng điền đầy đủ Họ tên, Email và Mật khẩu.");
                  return;
                }

                setIsSubmitting(true);
                setError("");
                setSuccessMsg("");

                try {
                  await createUser({
                    role: formData.role,
                    name: formData.name.trim(),
                    username: formData.username.trim(),
                    email: formData.email.trim(),
                    password: formData.password,
                  });
                  setSuccessMsg(
                    `Đã tạo tài khoản ${formData.role === "admin" ? "Quản trị viên" : "Nhân viên CSKH"} cho "${formData.name.trim()}" thành công!`
                  );
                  setFormData({
                    role: "agent",
                    name: "",
                    username: "",
                    email: "",
                    password: "",
                  });
                  await loadUsers();
                } catch (requestError) {
                  setError(formatError(requestError));
                } finally {
                  setIsSubmitting(false);
                }
              }}
            >
              <div className="form-grid">
                <label>
                  <span>Vai trò phân quyền</span>
                  <select
                    value={formData.role}
                    onChange={(event) =>
                      setFormData((current) => ({
                        ...current,
                        role: event.target.value,
                      }))
                    }
                  >
                    <option value="agent">Nhân viên CSKH (Agent)</option>
                    <option value="admin">Quản trị viên (Admin)</option>
                  </select>
                </label>

                <label>
                  <span>Họ và tên</span>
                  <input
                    type="text"
                    placeholder="VD: Trần Minh Anh"
                    value={formData.name}
                    onChange={(event) =>
                      setFormData((current) => ({
                        ...current,
                        name: event.target.value,
                      }))
                    }
                    required
                  />
                </label>

                <label>
                  <span>Tên đăng nhập (tuỳ chọn)</span>
                  <input
                    type="text"
                    placeholder="VD: cskh_minhanh (để trống sẽ dùng email)"
                    value={formData.username}
                    onChange={(event) =>
                      setFormData((current) => ({
                        ...current,
                        username: event.target.value,
                      }))
                    }
                  />
                </label>

                <label>
                  <span>Email tài khoản</span>
                  <input
                    type="email"
                    placeholder="cskh@migcool.vn"
                    value={formData.email}
                    onChange={(event) =>
                      setFormData((current) => ({
                        ...current,
                        email: event.target.value,
                      }))
                    }
                    required
                  />
                </label>

                <label>
                  <span>Mật khẩu (tối thiểu 6 ký tự)</span>
                  <input
                    type="password"
                    placeholder="Nhập mật khẩu..."
                    minLength={6}
                    value={formData.password}
                    onChange={(event) =>
                      setFormData((current) => ({
                        ...current,
                        password: event.target.value,
                      }))
                    }
                    required
                  />
                </label>
              </div>

              {error ? <p className="form-error">{error}</p> : null}
              {successMsg ? (
                <p
                  style={{
                    color: "#34D399",
                    background: "rgba(16, 185, 129, 0.12)",
                    border: "1px solid rgba(16, 185, 129, 0.25)",
                    padding: "10px 14px",
                    borderRadius: "var(--radius-sm)",
                    fontSize: "0.82rem",
                    marginBottom: "8px",
                  }}
                >
                  <i className="fa-solid fa-circle-check" style={{ marginRight: "6px" }} />
                  {successMsg}
                </p>
              ) : null}

              <div className="form-actions">
                <button
                  type="submit"
                  className="btn btn-primary"
                  disabled={isSubmitting}
                >
                  <i className="fa-solid fa-user-plus" />
                  <span>{isSubmitting ? "Đang tạo..." : "Tạo tài khoản"}</span>
                </button>
              </div>
            </form>
          </div>
        )}

        {/* Danh sách tài khoản nội bộ */}
        <div className="gc" style={{ padding: 0, overflow: "hidden" }}>
          <div className="panel-card-header" style={{ padding: "16px 20px", margin: 0 }}>
            <h3>Danh sách nhân sự nội bộ</h3>
            <span className="nav-badge">{users.length} tài khoản</span>
          </div>

          <div style={{ overflowX: "auto" }}>
            <table style={{ width: "100%", borderCollapse: "collapse", fontSize: ".82rem", textAlign: "left" }}>
              <thead>
                <tr style={{ borderBottom: "1px solid var(--border)", background: "var(--bg-input)" }}>
                  <th style={{ padding: "12px 18px", color: "var(--text-dim)", fontSize: ".68rem", textTransform: "uppercase", letterSpacing: ".05em", fontWeight: 600 }}>
                    Họ và tên / Tài khoản
                  </th>
                  <th style={{ padding: "12px 16px", color: "var(--text-dim)", fontSize: ".68rem", textTransform: "uppercase", letterSpacing: ".05em", fontWeight: 600 }}>
                    Email
                  </th>
                  <th style={{ padding: "12px 16px", color: "var(--text-dim)", fontSize: ".68rem", textTransform: "uppercase", letterSpacing: ".05em", fontWeight: 600 }}>
                    Vai trò
                  </th>
                  <th style={{ padding: "12px 16px", color: "var(--text-dim)", fontSize: ".68rem", textTransform: "uppercase", letterSpacing: ".05em", fontWeight: 600 }}>
                    Trạng thái
                  </th>
                  {isAdmin && (
                    <th style={{ padding: "12px 18px", color: "var(--text-dim)", fontSize: ".68rem", textTransform: "uppercase", letterSpacing: ".05em", fontWeight: 600, textAlign: "right" }}>
                      Quản trị
                    </th>
                  )}
                </tr>
              </thead>
              <tbody>
                {isLoadingUsers ? (
                  <tr>
                    <td colSpan={isAdmin ? 5 : 4} style={{ padding: "30px", textAlign: "center" }}>
                      <PageState type="loading" title="Đang tải dữ liệu..." compact />
                    </td>
                  </tr>
                ) : users.length === 0 ? (
                  <tr>
                    <td colSpan={isAdmin ? 5 : 4} style={{ padding: "30px", textAlign: "center" }}>
                      <PageState type="empty" title="Chưa có tài khoản nhân sự nào" compact />
                    </td>
                  </tr>
                ) : (
                  users.map((u) => {
                    const isAdm = u.is_superuser || u.role === "admin";
                    const isSelf = currentUser?.id === u.id;
                    const isActive = u.is_active !== false;
                    return (
                      <tr
                        key={u.id}
                        style={{
                          borderBottom: "1px solid var(--border-subtle)",
                          transition: "background var(--dur-fast)",
                          opacity: isActive ? 1 : 0.6,
                        }}
                        onMouseOver={(e) => (e.currentTarget.style.background = "var(--bg-card)")}
                        onMouseOut={(e) => (e.currentTarget.style.background = "transparent")}
                      >
                        <td style={{ padding: "14px 18px", fontWeight: 600, color: "var(--text)" }}>
                          <div style={{ display: "flex", alignItems: "center", gap: "10px" }}>
                            <div style={{ width: "30px", height: "30px", borderRadius: "var(--radius-xs)", background: isAdm ? "var(--amber-subtle)" : "var(--accent-subtle)", display: "flex", alignItems: "center", justifyContent: "center", fontSize: ".75rem", color: isAdm ? "var(--amber)" : "var(--accent-text)", fontWeight: 700 }}>
                              {(u.name || u.username || "U").charAt(0).toUpperCase()}
                            </div>
                            <div>
                              <div>
                                {u.name || u.username}
                                {isSelf && (
                                  <span style={{ marginLeft: "6px", fontSize: ".68rem", color: "var(--accent-text)", fontWeight: 500 }}>
                                    (Bạn)
                                  </span>
                                )}
                              </div>
                              <div style={{ fontSize: ".7rem", color: "var(--text-dim)", fontWeight: 400 }}>
                                @{u.username}
                              </div>
                            </div>
                          </div>
                        </td>
                        <td style={{ padding: "14px 16px", color: "var(--text-muted)" }}>
                          {u.email || "—"}
                        </td>
                        <td style={{ padding: "14px 16px" }}>
                          <span className={`pill ${isAdm ? "pill-open" : "pill-progress"}`}>
                            {isAdm ? "Quản trị viên" : "Nhân viên CSKH"}
                          </span>
                        </td>
                        <td style={{ padding: "14px 16px" }}>
                          {isActive ? (
                            <span style={{ display: "inline-flex", alignItems: "center", gap: "5px", color: "var(--emerald)", fontSize: ".76rem" }}>
                              <span style={{ width: "6px", height: "6px", borderRadius: "50%", background: "var(--emerald)" }} />
                              Hoạt động
                            </span>
                          ) : (
                            <span style={{ display: "inline-flex", alignItems: "center", gap: "5px", color: "var(--red)", fontSize: ".76rem" }}>
                              <span style={{ width: "6px", height: "6px", borderRadius: "50%", background: "var(--red)" }} />
                              Đã khóa
                            </span>
                          )}
                        </td>
                        {isAdmin && (
                          <td style={{ padding: "14px 18px", textAlign: "right" }}>
                            {isSelf ? (
                              <span style={{ fontSize: ".72rem", color: "var(--text-dim)" }}>Đang đăng nhập</span>
                            ) : (
                              <div style={{ display: "inline-flex", gap: "6px", alignItems: "center" }}>
                                <button
                                  type="button"
                                  className="btn btn-secondary btn-sm"
                                  style={{ padding: "4px 8px", fontSize: ".7rem" }}
                                  disabled={busyUserId === u.id}
                                  onClick={() => handleToggleRole(u)}
                                  title="Đổi vai trò Admin / CSKH"
                                >
                                  <i className="fa-solid fa-repeat" /> {isAdm ? "Hạ CSKH" : "Lên Admin"}
                                </button>
                                <button
                                  type="button"
                                  className="btn btn-secondary btn-sm"
                                  style={{ padding: "4px 8px", fontSize: ".7rem" }}
                                  disabled={busyUserId === u.id}
                                  onClick={() => handleToggleActive(u)}
                                  title={isActive ? "Tạm khóa tài khoản" : "Mở khóa tài khoản"}
                                >
                                  <i className={`fa-solid ${isActive ? "fa-lock" : "fa-lock-open"}`} />
                                </button>
                                <button
                                  type="button"
                                  className="btn btn-secondary btn-sm"
                                  style={{
                                    padding: "4px 8px",
                                    fontSize: ".7rem",
                                    color: "#EF4444",
                                    borderColor: "rgba(239, 68, 68, 0.3)",
                                  }}
                                  disabled={busyUserId === u.id}
                                  onClick={() => handleDeleteUser(u)}
                                  title="Xóa tài khoản"
                                >
                                  <i className="fa-solid fa-trash" />
                                </button>
                              </div>
                            )}
                          </td>
                        )}
                      </tr>
                    );
                  })
                )}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  );
}

export default SettingsPage;
