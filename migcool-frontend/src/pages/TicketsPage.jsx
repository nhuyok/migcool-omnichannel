import { useEffect, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { deleteTicket, getTickets, isAdminUser } from "../services/api";

function getPlatformMeta(p) {
  switch ((p || "").toLowerCase()) {
    case "facebook":
      return { name: "Facebook", icon: "fa-brands fa-facebook", color: "#3B82F6" };
    case "instagram":
      return { name: "Instagram", icon: "fa-brands fa-instagram", color: "#EC4899" };
    case "shopee":
      return { name: "Shopee", icon: "fa-solid fa-bag-shopping", color: "#F97316" };
    case "telegram":
      return { name: "Telegram", icon: "fa-brands fa-telegram", color: "#38BDF8" };
    default:
      return null;
  }
}

function getUrgencyMeta(u) {
  switch ((u || "medium").toLowerCase()) {
    case "critical":
      return {
        label: "Khẩn cấp",
        icon: "fa-solid fa-fire",
        color: "#EF4444",
        bg: "rgba(239, 68, 68, 0.14)",
        border: "rgba(239, 68, 68, 0.3)",
      };
    case "high":
      return {
        label: "Cao",
        icon: "fa-solid fa-arrow-up",
        color: "#F97316",
        bg: "rgba(249, 115, 22, 0.14)",
        border: "rgba(249, 115, 22, 0.3)",
      };
    case "low":
      return {
        label: "Thấp",
        icon: "fa-solid fa-arrow-down",
        color: "#10B981",
        bg: "rgba(16, 185, 129, 0.14)",
        border: "rgba(16, 185, 129, 0.28)",
      };
    default:
      return {
        label: "Trung bình",
        icon: "fa-solid fa-minus",
        color: "#3B82F6",
        bg: "rgba(59, 130, 246, 0.12)",
        border: "rgba(59, 130, 246, 0.26)",
      };
  }
}

function TicketsPage() {
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  const [allTickets, setAllTickets] = useState([]);
  const [curFilter, setCurFilter] = useState(searchParams.get("status") || "all");
  const [isLoading, setIsLoading] = useState(true);
  const [deletingId, setDeletingId] = useState(null);
  const isAdmin = isAdminUser();

  useEffect(() => {
    const paramStatus = searchParams.get("status");
    if (paramStatus) setCurFilter(paramStatus);
  }, [searchParams]);

  const loadTickets = async () => {
    setIsLoading(true);
    try {
      const d = await getTickets({ page_size: 100 });
      const list = d.results || d;
      setAllTickets(Array.isArray(list) ? list : []);
    } catch (err) {
      console.error("Failed to load tickets:", err);
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    loadTickets();
  }, []);

  const filtered =
    curFilter === "all"
      ? allTickets
      : curFilter === "pending"
      ? allTickets.filter((t) => t.status === "open" || t.status === "in_progress")
      : curFilter === "closed"
      ? allTickets.filter((t) => t.status === "closed" || t.status === "resolved")
      : allTickets.filter((t) => t.status === curFilter);

  const selectFilter = (val) => {
    setCurFilter(val);
    if (val === "all") setSearchParams({});
    else setSearchParams({ status: val });
  };

  const openTicketConversation = (t) => {
    if (t.conversation_id) {
      navigate(`/conversations?convo=${t.conversation_id}`);
    } else {
      navigate(`/tickets/${t.id}`);
    }
  };

  const handleDeleteTicket = async (e, t) => {
    e.stopPropagation();
    if (!isAdmin) return;
    if (!window.confirm(`Xác nhận XÓA vĩnh viễn Ticket #TK-${t.id} ("${t.title}")?`)) {
      return;
    }
    setDeletingId(t.id);
    try {
      await deleteTicket(t.id);
      setAllTickets((prev) => prev.filter((item) => item.id !== t.id));
    } catch (err) {
      alert(err?.data?.detail || "Không thể xóa ticket này.");
    } finally {
      setDeletingId(null);
    }
  };

  return (
    <div style={{ padding: "20px 24px", width: "100%", boxSizing: "border-box", display: "flex", flexDirection: "column", gap: "16px" }}>
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", flexWrap: "wrap", gap: "10px" }}>
        <div style={{ display: "flex", gap: "8px", flexWrap: "wrap" }}>
          <button
            className={`btn btn-sm ${curFilter === "all" ? "btn-secondary" : "btn-ghost"}`}
            onClick={() => selectFilter("all")}
          >
            Tất cả ({allTickets.length})
          </button>
          <button
            className={`btn btn-sm ${curFilter === "pending" ? "btn-secondary" : "btn-ghost"}`}
            onClick={() => selectFilter("pending")}
          >
            <i className="fa-solid fa-clock" style={{ color: "var(--amber)", marginRight: "4px" }} />
            Cần xử lý
          </button>
          <button
            className={`btn btn-sm ${curFilter === "open" ? "btn-secondary" : "btn-ghost"}`}
            onClick={() => selectFilter("open")}
          >
            <span className="pill pill-open">Chưa xử lý</span>
          </button>
          <button
            className={`btn btn-sm ${curFilter === "in_progress" ? "btn-secondary" : "btn-ghost"}`}
            onClick={() => selectFilter("in_progress")}
          >
            <span className="pill pill-progress">Đang xử lý</span>
          </button>
          <button
            className={`btn btn-sm ${curFilter === "closed" ? "btn-secondary" : "btn-ghost"}`}
            onClick={() => selectFilter("closed")}
          >
            <span className="pill pill-closed">Đã xử lý</span>
          </button>
        </div>
        <div style={{ display: "flex", gap: "10px" }}>
          <Link to="/conversations" className="btn btn-primary btn-sm">
            <i className="fa-solid fa-inbox" /> Trực Inbox
          </Link>
        </div>
      </div>

      <div className="gc" style={{ padding: 0, overflow: "hidden", width: "100%" }}>
        {isLoading ? (
          <div style={{ padding: "40px", textAlign: "center", color: "var(--text-dim)" }}>
            <div className="spin" />
            <p style={{ marginTop: "10px", fontSize: ".78rem" }}>Đang tải danh sách ticket...</p>
          </div>
        ) : filtered.length === 0 ? (
          <div style={{ padding: "40px", textAlign: "center", color: "var(--text-dim)", fontSize: ".82rem" }}>
            Không tìm thấy ticket nào
          </div>
        ) : (
          <div style={{ overflowX: "auto" }}>
            <table style={{ width: "100%", borderCollapse: "collapse", fontSize: ".82rem", textAlign: "left" }}>
              <thead>
                <tr style={{ borderBottom: "1px solid var(--border)", background: "var(--bg-input)" }}>
                  <th style={{ padding: "12px 18px", color: "var(--text-dim)", fontSize: ".68rem", textTransform: "uppercase", letterSpacing: ".05em", fontWeight: 600 }}>
                    Mã
                  </th>
                  <th style={{ padding: "12px 16px", color: "var(--text-dim)", fontSize: ".68rem", textTransform: "uppercase", letterSpacing: ".05em", fontWeight: 600 }}>
                    Tiêu đề Ticket
                  </th>
                  <th style={{ padding: "12px 16px", color: "var(--text-dim)", fontSize: ".68rem", textTransform: "uppercase", letterSpacing: ".05em", fontWeight: 600 }}>
                    Khách hàng
                  </th>
                  <th style={{ padding: "12px 16px", color: "var(--text-dim)", fontSize: ".68rem", textTransform: "uppercase", letterSpacing: ".05em", fontWeight: 600 }}>
                    Phân loại AI
                  </th>
                  <th style={{ padding: "12px 16px", color: "var(--text-dim)", fontSize: ".68rem", textTransform: "uppercase", letterSpacing: ".05em", fontWeight: 600 }}>
                    Mức độ
                  </th>
                  <th style={{ padding: "12px 16px", color: "var(--text-dim)", fontSize: ".68rem", textTransform: "uppercase", letterSpacing: ".05em", fontWeight: 600 }}>
                    Trạng thái
                  </th>
                  <th style={{ padding: "12px 18px", color: "var(--text-dim)", fontSize: ".68rem", textTransform: "uppercase", letterSpacing: ".05em", fontWeight: 600 }}>
                    Thời gian tạo
                  </th>
                  <th style={{ padding: "12px 18px", textAlign: "right" }}>Thao tác</th>
                </tr>
              </thead>
              <tbody>
                {filtered.map((t) => {
                  const stClass =
                    t.status === "open"
                      ? "pill-open"
                      : t.status === "in_progress"
                      ? "pill-progress"
                      : "pill-closed";
                  const stLabel =
                    t.status === "open"
                      ? "Chưa xử lý"
                      : t.status === "in_progress"
                      ? "Đang xử lý"
                      : "Đã xử lý";
                  const pMeta = getPlatformMeta(t.platform);
                  return (
                    <tr
                      key={t.id}
                      style={{ borderBottom: "1px solid var(--border-subtle)", transition: "background var(--dur-fast)", cursor: "pointer" }}
                      onMouseOver={(e) => (e.currentTarget.style.background = "var(--bg-card)")}
                      onMouseOut={(e) => (e.currentTarget.style.background = "transparent")}
                      onClick={() => openTicketConversation(t)}
                      title={`Nhấn để mở đúng hội thoại của ${t.customer_name || "khách hàng"}`}
                    >
                      <td style={{ padding: "14px 18px", fontWeight: 600, color: "var(--text-dim)", whiteSpace: "nowrap" }}>
                        #TK-{t.id}
                      </td>
                      <td style={{ padding: "14px 16px", fontWeight: 600, color: "var(--text)" }}>
                        {t.title}
                      </td>
                      <td style={{ padding: "14px 16px", color: "var(--text-muted)" }}>
                        <div style={{ display: "inline-flex", alignItems: "center", gap: "7px" }}>
                          {pMeta && (
                            <i className={pMeta.icon} style={{ color: pMeta.color, fontSize: ".85rem" }} title={pMeta.name} />
                          )}
                          <span>{t.customer_name || (t.customer ? `Khách #${t.customer}` : "—")}</span>
                        </div>
                      </td>
                      <td style={{ padding: "14px 16px" }}>
                        <div style={{ display: "inline-flex", alignItems: "center", gap: "6px", flexWrap: "wrap" }}>
                          {(t.latest_ai_intent ? t.latest_ai_intent === "Khiếu nại" : t.priority === "critical") ? (
                            <span style={{ display: "inline-flex", alignItems: "center", gap: "4px", background: "rgba(239, 68, 68, 0.15)", color: "#EF4444", padding: "2px 8px", borderRadius: "4px", fontWeight: 700, fontSize: ".72rem" }}>
                              <i className="fa-solid fa-triangle-exclamation" /> Khiếu nại
                            </span>
                          ) : (
                            <span style={{ display: "inline-flex", alignItems: "center", gap: "4px", background: "rgba(59, 130, 246, 0.15)", color: "#3B82F6", padding: "2px 8px", borderRadius: "4px", fontWeight: 700, fontSize: ".72rem" }}>
                              <i className="fa-solid fa-headset" /> {t.latest_ai_sub_intent === "Tra cứu đơn hàng" ? "Tra cứu đơn" : "Tư vấn"}
                            </span>
                          )}
                          {t.latest_ai_sentiment && (
                            <span style={{ fontSize: ".7rem", color: "var(--text-muted)" }}>
                              {t.latest_ai_sentiment === "Tiêu cực" ? "😡" : t.latest_ai_sentiment === "Tích cực" ? "😊" : "😐"} {t.latest_ai_sentiment}
                            </span>
                          )}
                        </div>
                      </td>
                      <td style={{ padding: "14px 16px", whiteSpace: "nowrap" }}>
                        {(() => {
                          const urg = getUrgencyMeta(t.latest_ai_urgency || t.priority);
                          return (
                            <span
                              style={{
                                display: "inline-flex",
                                alignItems: "center",
                                gap: "4px",
                                background: urg.bg,
                                color: urg.color,
                                border: `1px solid ${urg.border}`,
                                padding: "2px 8px",
                                borderRadius: "999px",
                                fontWeight: 700,
                                fontSize: ".7rem",
                              }}
                            >
                              <i className={urg.icon} style={{ fontSize: ".64rem" }} />
                              {urg.label}
                            </span>
                          );
                        })()}
                      </td>
                      <td style={{ padding: "14px 16px" }}>
                        <span className={`pill ${stClass}`}>{stLabel}</span>
                      </td>
                      <td style={{ padding: "14px 18px", color: "var(--text-dim)", whiteSpace: "nowrap" }}>
                        {new Date(t.created_at).toLocaleDateString("vi-VN")}
                      </td>
                      <td style={{ padding: "14px 18px", textAlign: "right", whiteSpace: "nowrap" }}>
                        <div style={{ display: "inline-flex", gap: "6px", alignItems: "center" }}>
                          <button
                            type="button"
                            className="btn btn-secondary btn-sm"
                            style={{ padding: "5px 10px", fontSize: ".72rem" }}
                            onClick={(e) => {
                              e.stopPropagation();
                              openTicketConversation(t);
                            }}
                          >
                            <i className="fa-solid fa-inbox" /> Trực chat
                          </button>
                          {isAdmin && (
                            <button
                              type="button"
                              className="btn btn-secondary btn-sm"
                              style={{
                                padding: "5px 8px",
                                fontSize: ".72rem",
                                color: "#EF4444",
                                borderColor: "rgba(239, 68, 68, 0.3)",
                              }}
                              disabled={deletingId === t.id}
                              onClick={(e) => handleDeleteTicket(e, t)}
                              title="Xóa Ticket (chỉ dành cho Admin)"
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

export default TicketsPage;
