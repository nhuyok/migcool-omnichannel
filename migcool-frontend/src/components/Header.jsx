import { useEffect, useState } from "react";
import { Headset, Moon, ShieldCheck, Sun, UserRound } from "lucide-react";
import { useLocation } from "react-router-dom";
import { getCurrentUser, isAdminUser } from "../services/api";

const PAGE_TITLES = {
  "/dashboard": "Tổng quan vận hành",
  "/conversations": "Hộp thư đến đa kênh",
  "/tickets": "Quản lý Tickets",
  "/customers": "Danh bạ khách hàng",
  "/settings": "Cài đặt & Phân quyền",
};

function getInitialTheme() {
  try {
    const saved = window.localStorage.getItem("migcoolTheme");
    if (saved === "light" || saved === "dark") return saved;
  } catch {
    // ignore storage errors
  }
  return document.documentElement.getAttribute("data-theme") === "light" ? "light" : "dark";
}

function Header() {
  const location = useLocation();
  const [theme, setTheme] = useState(getInitialTheme);
  const currentUser = getCurrentUser();
  const displayName = currentUser?.name || currentUser?.username || "Người dùng";
  const isAdmin = isAdminUser(currentUser);
  const roleLabel = isAdmin ? "Quản trị viên" : "Nhân viên CSKH";
  const pageTitle =
    PAGE_TITLES[location.pathname] ||
    (location.pathname.startsWith("/tickets/") ? "Chi tiết Ticket" : "Migcool Omnichannel");

  useEffect(() => {
    document.documentElement.setAttribute("data-theme", theme);
    try {
      window.localStorage.setItem("migcoolTheme", theme);
    } catch {
      // ignore
    }
    window.dispatchEvent(new Event("migcool-theme-change"));
  }, [theme]);

  const toggleTheme = () => {
    setTheme((prev) => (prev === "light" ? "dark" : "light"));
  };

  return (
    <header className="topbar">
      <div style={{ display: "flex", alignItems: "center", gap: "10px", minWidth: 0 }}>
        <span
          style={{
            fontSize: "0.9rem",
            fontWeight: 600,
            color: "var(--text)",
            whiteSpace: "nowrap",
            overflow: "hidden",
            textOverflow: "ellipsis",
          }}
        >
          {pageTitle}
        </span>
      </div>

      <div className="topbar-actions">
        {/* Nút chuyển đổi giao diện Sáng / Tối */}
        <button
          type="button"
          className="theme-toggle-btn"
          onClick={toggleTheme}
          title={theme === "light" ? "Chuyển sang giao diện Tối" : "Chuyển sang giao diện Sáng"}
          aria-label="Chuyển đổi giao diện Sáng / Tối"
        >
          {theme === "light" ? (
            <>
              <Moon size={14} style={{ color: "#2563EB" }} />
              <span>Tối</span>
            </>
          ) : (
            <>
              <Sun size={14} style={{ color: "#FBBF24" }} />
              <span>Sáng</span>
            </>
          )}
        </button>

        {/* Huy hiệu phân quyền ngang hàng */}
        <span
          style={{
            display: "inline-flex",
            alignItems: "center",
            gap: "5px",
            height: "32px",
            fontSize: "0.73rem",
            fontWeight: 600,
            padding: "0 11px",
            borderRadius: "999px",
            whiteSpace: "nowrap",
            background: isAdmin
              ? theme === "light"
                ? "rgba(217, 119, 6, 0.12)"
                : "rgba(245, 158, 11, 0.14)"
              : theme === "light"
              ? "rgba(37, 99, 235, 0.10)"
              : "rgba(59, 130, 246, 0.14)",
            color: isAdmin
              ? theme === "light"
                ? "#B45309"
                : "#FBBF24"
              : theme === "light"
              ? "#1D4ED8"
              : "#60A5FA",
            border: isAdmin
              ? "1px solid rgba(245, 158, 11, 0.32)"
              : "1px solid rgba(59, 130, 246, 0.32)",
          }}
        >
          {isAdmin ? <ShieldCheck size={13} /> : <Headset size={13} />}
          {roleLabel}
        </span>

        {/* Thông tin người dùng */}
        <div className="user-chip">
          <div className="user-avatar">
            <UserRound size={15} />
          </div>
          <div style={{ display: "flex", alignItems: "center", gap: "6px" }}>
            <strong>{displayName}</strong>
            {currentUser?.email && <span>· {currentUser.email}</span>}
          </div>
        </div>
      </div>
    </header>
  );
}

export default Header;
