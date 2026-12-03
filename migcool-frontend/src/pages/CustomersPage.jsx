import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { deleteCustomer, getCustomers, isAdminUser } from "../services/api";

const PLATFORM_BADGES = {
  facebook: { label: "Facebook", icon: "fa-brands fa-facebook", color: "#3B82F6" },
  instagram: { label: "Instagram", icon: "fa-brands fa-instagram", color: "#EC4899" },
  shopee: { label: "Shopee", icon: "fa-solid fa-bag-shopping", color: "#F97316" },
  telegram: { label: "Telegram", icon: "fa-brands fa-telegram", color: "#38BDF8" },
};

function CustomersPage() {
  const navigate = useNavigate();
  const [customers, setCustomers] = useState([]);
  const [searchQuery, setSearchQuery] = useState("");
  const [isLoading, setIsLoading] = useState(true);
  const [deletingId, setDeletingId] = useState(null);
  const isAdmin = isAdminUser();

  const loadCustomers = async () => {
    setIsLoading(true);
    try {
      const d = await getCustomers({ page_size: 200 });
      const list = d.results || d;
      setCustomers(Array.isArray(list) ? list : []);
    } catch (err) {
      console.error("Failed to load customers:", err);
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    loadCustomers();
  }, []);

  const filteredCustomers = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    if (!q) return customers;
    return customers.filter((c) => {
      const name = (c.name || "").toLowerCase();
      const phone = (c.phone || "").toLowerCase();
      const email = (c.email || "").toLowerCase();
      const code = `#cust-${c.id}`;
      const platText = (c.platforms || [])
        .map((p) => `${p} ${PLATFORM_BADGES[p]?.label || ""}`)
        .join(" ")
        .toLowerCase();
      return (
        name.includes(q) ||
        phone.includes(q) ||
        email.includes(q) ||
        code.includes(q) ||
        String(c.id).includes(q) ||
        platText.includes(q)
      );
    });
  }, [customers, searchQuery]);

  const handleDeleteCustomer = async (e, c) => {
    e.stopPropagation();
    if (!isAdmin) return;
    if (!window.confirm(`Xác nhận XÓA hồ sơ khách hàng "${c.name}" (#CUST-${c.id})?`)) {
      return;
    }
    setDeletingId(c.id);
    try {
      await deleteCustomer(c.id);
      setCustomers((prev) => prev.filter((item) => item.id !== c.id));
    } catch (err) {
      alert(err?.data?.detail || "Không thể xóa khách hàng này.");
    } finally {
      setDeletingId(null);
    }
  };

  return (
    <div style={{ padding: "20px 24px", width: "100%", boxSizing: "border-box", display: "flex", flexDirection: "column", gap: "16px" }}>
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", flexWrap: "wrap", gap: "12px" }}>
        <div style={{ display: "flex", alignItems: "center", gap: "12px", flex: "1 1 320px", flexWrap: "wrap" }}>
          <div style={{ display: "flex", alignItems: "center", gap: "8px" }}>
            <span style={{ fontSize: ".85rem", fontWeight: 600, color: "var(--text)" }}>Tổng khách hàng:</span>
            <span className="nav-badge" id="cust-count">
              {searchQuery.trim()
                ? `${filteredCustomers.length} / ${customers.length}`
                : customers.length}
            </span>
          </div>

          {/* Thanh tìm kiếm khách hàng hoạt động trực tiếp */}
          <div
            style={{
              position: "relative",
              flex: "1 1 260px",
              maxWidth: "420px",
            }}
          >
            <i
              className="fa-solid fa-magnifying-glass"
              style={{
                position: "absolute",
                left: "12px",
                top: "50%",
                transform: "translateY(-50%)",
                color: "var(--text-dim)",
                fontSize: ".78rem",
                pointerEvents: "none",
              }}
            />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Tìm khách theo tên, SĐT, email, kênh (Shopee, Facebook...)..."
              aria-label="Tìm kiếm khách hàng"
              style={{
                width: "100%",
                padding: "8px 32px 8px 34px",
                fontSize: ".8rem",
                borderRadius: "var(--radius-sm)",
                background: "var(--bg-panel)",
                border: "1px solid var(--border)",
                color: "var(--text)",
              }}
            />
            {searchQuery && (
              <button
                type="button"
                onClick={() => setSearchQuery("")}
                title="Xóa từ khóa tìm kiếm"
                style={{
                  position: "absolute",
                  right: "8px",
                  top: "50%",
                  transform: "translateY(-50%)",
                  background: "none",
                  border: "none",
                  color: "var(--text-dim)",
                  cursor: "pointer",
                  fontSize: ".85rem",
                  padding: "2px 4px",
                }}
              >
                ×
              </button>
            )}
          </div>
        </div>

        <div style={{ display: "flex", gap: "10px" }}>
          <Link to="/conversations" className="btn btn-primary btn-sm">
            <i className="fa-solid fa-inbox" /> Trực Inbox
          </Link>
        </div>
      </div>

      <div className="gc" style={{ padding: 0, overflow: "hidden" }}>
        {isLoading ? (
          <div style={{ padding: "40px", textAlign: "center", color: "var(--text-dim)" }}>
            <div className="spin" />
            <p style={{ marginTop: "10px", fontSize: ".78rem" }}>Đang tải danh bạ khách hàng...</p>
          </div>
        ) : filteredCustomers.length === 0 ? (
          <div style={{ padding: "40px", textAlign: "center", color: "var(--text-dim)", fontSize: ".84rem" }}>
            {searchQuery.trim()
              ? `Không tìm thấy khách hàng nào khớp với "${searchQuery.trim()}"`
              : "Không có khách hàng nào"}
          </div>
        ) : (
          <div style={{ overflowX: "auto" }}>
            <table style={{ width: "100%", borderCollapse: "collapse", fontSize: ".82rem", textAlign: "left" }}>
              <thead>
                <tr style={{ borderBottom: "1px solid var(--border)", background: "var(--bg-input)" }}>
                  <th style={{ padding: "12px 18px", color: "var(--text-dim)", fontSize: ".68rem", textTransform: "uppercase", letterSpacing: ".05em", fontWeight: 600 }}>
                    Mã KH
                  </th>
                  <th style={{ padding: "12px 16px", color: "var(--text-dim)", fontSize: ".68rem", textTransform: "uppercase", letterSpacing: ".05em", fontWeight: 600 }}>
                    Họ và tên
                  </th>
                  <th style={{ padding: "12px 16px", color: "var(--text-dim)", fontSize: ".68rem", textTransform: "uppercase", letterSpacing: ".05em", fontWeight: 600 }}>
                    Kênh liên hệ
                  </th>
                  <th style={{ padding: "12px 16px", color: "var(--text-dim)", fontSize: ".68rem", textTransform: "uppercase", letterSpacing: ".05em", fontWeight: 600 }}>
                    Số điện thoại
                  </th>
                  <th style={{ padding: "12px 16px", color: "var(--text-dim)", fontSize: ".68rem", textTransform: "uppercase", letterSpacing: ".05em", fontWeight: 600 }}>
                    Email
                  </th>
                  <th style={{ padding: "12px 18px", color: "var(--text-dim)", fontSize: ".68rem", textTransform: "uppercase", letterSpacing: ".05em", fontWeight: 600 }}>
                    Ngày tham gia
                  </th>
                  <th style={{ padding: "12px 18px", textAlign: "right" }}>Thao tác</th>
                </tr>
              </thead>
              <tbody>
                {filteredCustomers.map((c) => {
                  const plats = c.platforms || [];
                  return (
                    <tr
                      key={c.id}
                      style={{ borderBottom: "1px solid var(--border-subtle)", transition: "background var(--dur-fast)", cursor: "pointer" }}
                      onMouseOver={(e) => (e.currentTarget.style.background = "var(--bg-card)")}
                      onMouseOut={(e) => (e.currentTarget.style.background = "transparent")}
                      onClick={() =>
                        navigate(
                          c.latest_conversation_id
                            ? `/conversations?convo=${c.latest_conversation_id}`
                            : "/conversations"
                        )
                      }
                    >
                      <td style={{ padding: "14px 18px", fontWeight: 600, color: "var(--text-dim)", whiteSpace: "nowrap" }}>
                        #CUST-{c.id}
                      </td>
                      <td style={{ padding: "14px 16px", fontWeight: 600, color: "var(--text)" }}>
                        <div style={{ display: "flex", alignItems: "center", gap: "8px" }}>
                          <div style={{ width: "28px", height: "28px", borderRadius: "var(--radius-xs)", background: "var(--accent-subtle)", display: "flex", alignItems: "center", justifyContent: "center", fontSize: ".75rem", fontWeight: 700, color: "var(--accent-text)", flexShrink: 0 }}>
                            {c.name ? c.name.charAt(0).toUpperCase() : "K"}
                          </div>
                          <span>{c.name}</span>
                        </div>
                      </td>
                      <td style={{ padding: "14px 16px" }}>
                        <div style={{ display: "flex", gap: "6px", flexWrap: "wrap" }}>
                          {plats.length === 0 ? (
                            <span style={{ color: "var(--text-dim)", fontSize: ".74rem" }}>—</span>
                          ) : (
                            plats.map((p) => {
                              const meta = PLATFORM_BADGES[p] || { label: p, icon: "fa-solid fa-globe", color: "#94A3B8" };
                              return (
                                <span
                                  key={p}
                                  style={{
                                    display: "inline-flex",
                                    alignItems: "center",
                                    gap: "5px",
                                    fontSize: ".72rem",
                                    padding: "2px 8px",
                                    borderRadius: "6px",
                                    background: "rgba(255,255,255,0.05)",
                                    border: "1px solid var(--border)",
                                    color: "var(--text-muted)",
                                  }}
                                >
                                  <i className={meta.icon} style={{ color: meta.color }} />
                                  {meta.label}
                                </span>
                              );
                            })
                          )}
                        </div>
                      </td>
                      <td style={{ padding: "14px 16px", color: "var(--text-muted)" }}>
                        {c.phone || "Chưa có SĐT"}
                      </td>
                      <td style={{ padding: "14px 16px", color: "var(--text-dim)" }}>
                        {c.email || "Chưa có email"}
                      </td>
                      <td style={{ padding: "14px 18px", color: "var(--text-dim)", whiteSpace: "nowrap" }}>
                        {new Date(c.created_at).toLocaleDateString("vi-VN")}
                      </td>
                      <td style={{ padding: "14px 18px", textAlign: "right", whiteSpace: "nowrap" }}>
                        <div style={{ display: "inline-flex", gap: "6px", alignItems: "center" }}>
                          <button
                            type="button"
                            className="btn btn-secondary btn-sm"
                            style={{ padding: "4px 8px", fontSize: ".7rem" }}
                            onClick={(e) => {
                              e.stopPropagation();
                              navigate(
                                c.latest_conversation_id
                                  ? `/conversations?convo=${c.latest_conversation_id}`
                                  : "/conversations"
                              );
                            }}
                          >
                            <i className="fa-solid fa-comment" /> Nhắn tin
                          </button>
                          {isAdmin && (
                            <button
                              type="button"
                              className="btn btn-secondary btn-sm"
                              style={{
                                padding: "4px 8px",
                                fontSize: ".7rem",
                                color: "#EF4444",
                                borderColor: "rgba(239, 68, 68, 0.3)",
                              }}
                              disabled={deletingId === c.id}
                              onClick={(e) => handleDeleteCustomer(e, c)}
                              title="Xóa khách hàng (chỉ dành cho Admin)"
                            >
                              <i className="fa-solid fa-trash" />
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}

export default CustomersPage;
