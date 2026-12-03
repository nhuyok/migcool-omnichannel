import {
  ChevronLeft,
  Inbox,
  LayoutDashboard,
  LogOut,
  Plus,
  Settings,
  Ticket,
  Users,
} from "lucide-react";
import { NavLink, useNavigate } from "react-router-dom";
import { clearCurrentUser, getCurrentUser, isAdminUser } from "../services/api";

const mainItems = [
  { to: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
  { to: "/conversations", label: "Hộp thư đến", icon: Inbox },
  { to: "/tickets", label: "Tickets", icon: Ticket },
  { to: "/customers", label: "Khách hàng", icon: Users },
  { to: "/settings", label: "Cài đặt", icon: Settings },
];

function Sidebar({ isCollapsed, onToggle }) {
  const navigate = useNavigate();
  const currentUser = getCurrentUser();

  return (
    <aside className={isCollapsed ? "sidebar is-collapsed" : "sidebar"}>
      <div className="sidebar-top">
        {isCollapsed ? (
          <div className="sidebar-brand-collapsed-wrapper">
            <span
              className="sidebar-brand-icon"
              onClick={onToggle}
              title="Mở rộng menu"
              style={{ cursor: "pointer" }}
            >
              M
            </span>
            <button
              className="collapse-button is-collapsed"
              type="button"
              aria-label="Mở rộng menu"
              onClick={onToggle}
              title="Mở rộng menu"
            >
              <ChevronLeft size={15} style={{ transform: "rotate(180deg)" }} />
            </button>
          </div>
        ) : (
          <>
            <div className="sidebar-brand">
              <h1>
                <span>Migcool</span> Omnichannel
              </h1>
            </div>

            <button
              className="collapse-button"
              type="button"
              aria-label="Thu gọn menu"
              onClick={onToggle}
              title="Thu gọn menu"
            >
              <ChevronLeft size={16} />
            </button>
          </>
        )}
      </div>

      <nav className="sidebar-nav">
        <button
          className="sidebar-create-button"
          type="button"
          onClick={() => navigate("/tickets", { state: { openCreate: true } })}
          title={isCollapsed ? "Tạo Ticket" : undefined}
        >
          <Plus size={18} />
          {!isCollapsed && <span className="nav-link-label">Tạo Ticket</span>}
        </button>

        {mainItems.map(({ to, label, icon: Icon }) => (
          <NavLink
            key={to}
            to={to}
            className={({ isActive }) =>
              isActive ? "nav-link active" : "nav-link"
            }
            title={isCollapsed ? label : undefined}
          >
            <Icon size={19} />
            {!isCollapsed && <span className="nav-link-label">{label}</span>}
          </NavLink>
        ))}
      </nav>

      <div className="sidebar-footer">
        {currentUser && !isCollapsed && (
          <div className="sidebar-user-info">
            <div className="sidebar-user-avatar">
              {(currentUser.name || currentUser.username || "U")[0].toUpperCase()}
            </div>
            <div className="sidebar-user-details">
              <strong>{currentUser.name || currentUser.username}</strong>
              <span>{isAdminUser(currentUser) ? "Quản trị viên (Admin)" : "Nhân viên CSKH"}</span>
            </div>
          </div>
        )}
        <button
          type="button"
          className="nav-link nav-link-logout"
          onClick={() => {
            clearCurrentUser();
            navigate("/login");
          }}
          title={isCollapsed ? "Đăng xuất" : undefined}
        >
          <LogOut size={19} />
          {!isCollapsed && <span className="nav-link-label">Đăng xuất</span>}
        </button>
      </div>
    </aside>
  );
}

export default Sidebar;
