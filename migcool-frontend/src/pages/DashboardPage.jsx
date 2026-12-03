import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { getDashboardMetrics } from "../services/api";

function formatResponseTime(seconds) {
  if (seconds === null || seconds === undefined || Number.isNaN(seconds)) {
    return "Chưa có";
  }
  if (seconds < 60) {
    return `${Math.round(seconds)} giây`;
  }
  if (seconds < 3600) {
    return `${(seconds / 60).toFixed(1)} phút`;
  }
  return `${(seconds / 3600).toFixed(1)} giờ`;
}

function hexToRgba(hex, alpha) {
  if (!hex || !hex.startsWith("#") || hex.length !== 7) return hex;
  const r = parseInt(hex.slice(1, 3), 16);
  const g = parseInt(hex.slice(3, 5), 16);
  const b = parseInt(hex.slice(5, 7), 16);
  return `rgba(${r}, ${g}, ${b}, ${alpha})`;
}

function getPlatformIcon(platform) {
  switch ((platform || "").toLowerCase()) {
    case "telegram":
      return { icon: "fa-brands fa-telegram", color: "#38BDF8", label: "Telegram" };
    case "facebook":
      return { icon: "fa-brands fa-facebook", color: "#3B82F6", label: "Facebook" };
    case "instagram":
      return { icon: "fa-brands fa-instagram", color: "#EC4899", label: "Instagram" };
    case "zalo":
      return { icon: "fa-solid fa-comment-dots", color: "#06B6D4", label: "Zalo" };
    case "tiktok_shop":
    case "tiktok":
      return { icon: "fa-brands fa-tiktok", color: "#F43F5E", label: "TikTok Shop" };
    case "shopee":
      return { icon: "fa-solid fa-bag-shopping", color: "#F97316", label: "Shopee" };
    default:
      return { icon: "fa-solid fa-globe", color: "#94A3B8", label: "Khác" };
  }
}

const PEAK_SLOT_LABELS = ["00–04h", "04–08h", "08–12h", "12–16h", "16–20h", "20–24h"];
const SENTIMENT_META = [
  { key: "positive", label: "😊 Tích cực", short: "Tích cực", color: "#10B981" },
  { key: "neutral", label: "😐 Trung tính", short: "Trung tính", color: "#F59E0B" },
  { key: "negative", label: "😡 Tiêu cực", short: "Tiêu cực", color: "#EF4444" },
];
const STATUS_SERIES = [
  { key: "open", label: "Chưa xử lý", color: "#F59E0B" },
  { key: "in_progress", label: "Đang xử lý", color: "#3B82F6" },
  { key: "closed", label: "Đã xử lý", color: "#10B981" },
];

function DashboardPage() {
  const navigate = useNavigate();
  const [metrics, setMetrics] = useState(null);
  const [isLoading, setIsLoading] = useState(true);
  const [themeVersion, setThemeVersion] = useState(0);

  useEffect(() => {
    const onThemeChange = () => setThemeVersion((v) => v + 1);
    window.addEventListener("migcool-theme-change", onThemeChange);
    return () => window.removeEventListener("migcool-theme-change", onThemeChange);
  }, []);

  // Bộ lọc chéo kiểu Tableau (liên kết đồng bộ tất cả biểu đồ & KPI)
  const [filters, setFilters] = useState({
    platform: "",
    sentiment: "",
    intent: "",
    status: "",
    date: "",
    hour_slot: "",
  });

  const msgChartRef = useRef(null);
  const channelChartRef = useRef(null);
  const peakChartRef = useRef(null);
  const sentimentChartRef = useRef(null);
  const statusChannelChartRef = useRef(null);

  const msgChartInstance = useRef(null);
  const channelChartInstance = useRef(null);
  const peakChartInstance = useRef(null);
  const sentimentChartInstance = useRef(null);
  const statusChannelChartInstance = useRef(null);

  // Lưu ref dữ liệu mới nhất để handler onClick của Chart.js luôn đọc đúng mà không cần destroy/recreate chart
  const latestMetricsRef = useRef(null);
  latestMetricsRef.current = metrics;

  const toggleFilter = useCallback((key, value) => {
    const strVal = String(value);
    setFilters((prev) => ({
      ...prev,
      [key]: prev[key] === strVal ? "" : strVal,
    }));
  }, []);

  const toggleFilterRef = useRef(toggleFilter);
  toggleFilterRef.current = toggleFilter;

  const clearAllFilters = () => {
    setFilters({ platform: "", sentiment: "", intent: "", status: "", date: "", hour_slot: "" });
  };

  const hasAnyFilter = Boolean(
    filters.platform ||
      filters.sentiment ||
      filters.intent ||
      filters.status ||
      filters.date ||
      filters.hour_slot !== ""
  );

  const loadDashboardData = useCallback(async (activeFilters) => {
    setIsLoading(true);
    try {
      const data = await getDashboardMetrics(activeFilters);
      setMetrics(data || null);
    } catch (err) {
      console.error("Error loading dashboard metrics:", err);
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    loadDashboardData(filters);
  }, [filters, loadDashboardData]);

  // Hủy chart CHỈ KHI rời khỏi trang (không destroy/recreate mỗi lần bấm lọc -> hết hẳn chớp nháy & xoay 2 vòng!)
  useEffect(() => {
    return () => {
      if (msgChartInstance.current) msgChartInstance.current.destroy();
      if (channelChartInstance.current) channelChartInstance.current.destroy();
      if (peakChartInstance.current) peakChartInstance.current.destroy();
      if (sentimentChartInstance.current) sentimentChartInstance.current.destroy();
      if (statusChannelChartInstance.current) statusChannelChartInstance.current.destroy();
    };
  }, []);

  // Xây đường dẫn điều hướng sang Inbox mang theo bộ lọc hiện tại
  const buildInboxUrl = (overrides = {}) => {
    const params = new URLSearchParams();
    const merged = {
      platform: filters.platform,
      sentiment: filters.sentiment,
      intent: filters.intent,
      status: filters.status,
      ...overrides,
    };
    Object.entries(merged).forEach(([k, v]) => {
      if (v) params.set(k, v);
    });
    const qs = params.toString();
    return qs ? `/conversations?${qs}` : "/conversations";
  };

  // Cập nhật mượt in-place 5 biểu đồ Chart.js (CHỈ chạy 1 lần khi metrics trả về hoặc đổi Sáng/Tối!)
  useEffect(() => {
    if (!window.Chart || !metrics) return;

    const isLight = document.documentElement.getAttribute("data-theme") === "light";
    const gridColor = isLight ? "rgba(15, 23, 42, 0.08)" : "rgba(255, 255, 255, 0.04)";
    const tickColor = isLight ? "#475569" : "#94A3B8";
    const doughnutBorder = isLight ? "#FFFFFF" : "#0F121B";

    const applied = metrics.applied_filters || {};
    const fPlatform = applied.platform || "";
    const fSentiment = applied.sentiment || "";
    const fStatus = applied.status || "";
    const fDate = applied.date || "";
    const fHourSlot = applied.hour_slot !== null && applied.hour_slot !== undefined ? Number(applied.hour_slot) : -1;

    // ── 1. Biểu đồ đường: Lưu lượng tin nhắn 7 ngày gần nhất ──
    if (msgChartRef.current) {
      const days = metrics.messages_last_7_days || { labels: [], inbound: [], outbound: [] };
      const selectedDateIdx = fDate ? days.labels.indexOf(fDate) : -1;
      const pointRadii = days.labels.map((_, idx) => (idx === selectedDateIdx ? 7 : 3.5));
      const inPointColors = days.labels.map((_, idx) => (idx === selectedDateIdx ? "#F59E0B" : "#3B82F6"));

      if (!msgChartInstance.current) {
        const ctx = msgChartRef.current.getContext("2d");
        msgChartInstance.current = new window.Chart(ctx, {
          type: "line",
          data: {
            labels: days.labels,
            datasets: [
              {
                label: "Tin khách gửi",
                data: days.inbound,
                borderColor: "#3B82F6",
                backgroundColor: "rgba(59, 130, 246, 0.12)",
                tension: 0.35,
                fill: true,
                pointRadius: pointRadii,
                pointBackgroundColor: inPointColors,
                pointHoverRadius: 7,
              },
              {
                label: "Nhân viên trả lời",
                data: days.outbound,
                borderColor: "#10B981",
                backgroundColor: "rgba(16, 185, 129, 0.08)",
                tension: 0.35,
                fill: true,
                pointRadius: pointRadii,
                pointHoverRadius: 7,
              },
            ],
          },
          options: {
            responsive: true,
            maintainAspectRatio: false,
            animation: { duration: 260 },
            interaction: { mode: "index", intersect: false },
            onHover: (event, elements) => {
              if (event.native?.target) {
                event.native.target.style.cursor = elements.length > 0 ? "pointer" : "default";
              }
            },
            onClick: (_event, elements) => {
              if (elements.length > 0) {
                const labels = latestMetricsRef.current?.messages_last_7_days?.labels || [];
                const clickedDate = labels[elements[0].index];
                if (clickedDate) toggleFilterRef.current("date", clickedDate);
              }
            },
            plugins: { legend: { display: false } },
            scales: {
              x: {
                grid: { color: "rgba(255,255,255,0.04)" },
                ticks: { color: "#94A3B8", font: { family: "Inter", size: 11 } },
              },
              y: {
                beginAtZero: true,
                grid: { color: "rgba(255,255,255,0.04)" },
                ticks: { color: "#94A3B8", precision: 0, font: { family: "Inter", size: 11 } },
              },
            },
          },
        });
      } else {
        const ch = msgChartInstance.current;
        ch.data.labels = days.labels;
        ch.data.datasets[0].data = days.inbound;
        ch.data.datasets[0].pointRadius = pointRadii;
        ch.data.datasets[0].pointBackgroundColor = inPointColors;
        ch.data.datasets[1].data = days.outbound;
        ch.data.datasets[1].pointRadius = pointRadii;
        ch.update();
      }
    }

    // ── 2. Biểu đồ tròn: Tỷ lệ theo Kênh tương tác (cập nhật in-place, KHÔNG xoay lại vòng!) ──
    if (channelChartRef.current) {
      const channels = metrics.channel_breakdown || [];
      const hasChannelData = channels.length > 0;
      const labels = hasChannelData ? channels.map((c) => c.label) : ["Chưa có dữ liệu"];
      const values = hasChannelData ? channels.map((c) => c.count) : [1];
      const bgColors = hasChannelData
        ? channels.map((c) => (fPlatform && fPlatform !== c.key ? hexToRgba(c.color, 0.25) : c.color))
        : ["#334155"];
      const offsets = hasChannelData ? channels.map((c) => (fPlatform === c.key ? 12 : 0)) : [0];

      if (!channelChartInstance.current) {
        const ctx = channelChartRef.current.getContext("2d");
        channelChartInstance.current = new window.Chart(ctx, {
          type: "doughnut",
          data: {
            labels,
            datasets: [{ data: values, backgroundColor: bgColors, offset: offsets, borderWidth: 2, borderColor: "#0F121B" }],
          },
          options: {
            responsive: true,
            maintainAspectRatio: false,
            cutout: "68%",
            animation: { animateRotate: false, duration: 240 },
            onHover: (event, elements) => {
              if (event.native?.target) {
                const list = latestMetricsRef.current?.channel_breakdown || [];
                event.native.target.style.cursor = list.length > 0 && elements.length > 0 ? "pointer" : "default";
              }
            },
            onClick: (_event, elements) => {
              const list = latestMetricsRef.current?.channel_breakdown || [];
              if (list.length > 0 && elements.length > 0) {
                const clicked = list[elements[0].index];
                if (clicked?.key) toggleFilterRef.current("platform", clicked.key);
              }
            },
            plugins: { legend: { display: false } },
          },
        });
      } else {
        const ch = channelChartInstance.current;
        ch.data.labels = labels;
        ch.data.datasets[0].data = values;
        ch.data.datasets[0].backgroundColor = bgColors;
        ch.data.datasets[0].offset = offsets;
        ch.update();
      }
    }

    // ── 3. Biểu đồ cột: Khung giờ cao điểm Peak Hours ──
    if (peakChartRef.current) {
      const peak = metrics.peak_hours || { labels: PEAK_SLOT_LABELS, counts: [0, 0, 0, 0, 0, 0] };
      const maxVal = Math.max(...(peak.counts || [0]), 0);
      const barColors = (peak.counts || []).map((v, idx) => {
        if (fHourSlot !== -1) {
          return idx === fHourSlot ? "#10B981" : "rgba(59, 130, 246, 0.22)";
        }
        return v > 0 && v === maxVal ? "#F59E0B" : "rgba(59, 130, 246, 0.72)";
      });

      if (!peakChartInstance.current) {
        const ctx = peakChartRef.current.getContext("2d");
        peakChartInstance.current = new window.Chart(ctx, {
          type: "bar",
          data: {
            labels: peak.labels,
            datasets: [{ label: "Tin khách gửi", data: peak.counts, backgroundColor: barColors, borderRadius: 6, maxBarThickness: 38 }],
          },
          options: {
            responsive: true,
            maintainAspectRatio: false,
            animation: { duration: 260 },
            onHover: (event, elements) => {
              if (event.native?.target) {
                event.native.target.style.cursor = elements.length > 0 ? "pointer" : "default";
              }
            },
            onClick: (_event, elements) => {
              if (elements.length > 0) {
                toggleFilterRef.current("hour_slot", elements[0].index);
              }
            },
            plugins: { legend: { display: false } },
            scales: {
              x: {
                grid: { display: false },
                ticks: { color: "#94A3B8", font: { family: "Inter", size: 11 } },
              },
              y: {
                beginAtZero: true,
                grid: { color: "rgba(255,255,255,0.04)" },
                ticks: { color: "#94A3B8", precision: 0, font: { family: "Inter", size: 11 } },
              },
            },
          },
        });
      } else {
        const ch = peakChartInstance.current;
        ch.data.labels = peak.labels;
        ch.data.datasets[0].data = peak.counts;
        ch.data.datasets[0].backgroundColor = barColors;
        ch.update();
      }
    }

    // ── 4. Biểu đồ tròn: Tỷ lệ Cảm xúc khách hàng AI (cập nhật in-place, KHÔNG xoay lại vòng!) ──
    if (sentimentChartRef.current) {
      const sent = metrics.ai_breakdown?.sentiment || { positive: 0, neutral: 0, negative: 0 };
      const totalSent = sent.positive + sent.neutral + sent.negative;
      const labels = totalSent > 0 ? SENTIMENT_META.map((m) => m.short) : ["Chưa có phân tích"];
      const values = totalSent > 0 ? [sent.positive, sent.neutral, sent.negative] : [1];
      const colors = totalSent > 0
        ? SENTIMENT_META.map((item) => (fSentiment && fSentiment !== item.key ? hexToRgba(item.color, 0.25) : item.color))
        : ["#334155"];
      const offsets = totalSent > 0 ? SENTIMENT_META.map((item) => (fSentiment === item.key ? 12 : 0)) : [0];

      if (!sentimentChartInstance.current) {
        const ctx = sentimentChartRef.current.getContext("2d");
        sentimentChartInstance.current = new window.Chart(ctx, {
          type: "doughnut",
          data: {
            labels,
            datasets: [{ data: values, backgroundColor: colors, offset: offsets, borderWidth: 2, borderColor: "#0F121B" }],
          },
          options: {
            responsive: true,
            maintainAspectRatio: false,
            cutout: "68%",
            animation: { animateRotate: false, duration: 240 },
            onHover: (event, elements) => {
              if (event.native?.target) {
                const s = latestMetricsRef.current?.ai_breakdown?.sentiment || {};
                const hasData = (s.positive || 0) + (s.neutral || 0) + (s.negative || 0) > 0;
                event.native.target.style.cursor = hasData && elements.length > 0 ? "pointer" : "default";
              }
            },
            onClick: (_event, elements) => {
              const s = latestMetricsRef.current?.ai_breakdown?.sentiment || {};
              const hasData = (s.positive || 0) + (s.neutral || 0) + (s.negative || 0) > 0;
              if (hasData && elements.length > 0) {
                const clicked = SENTIMENT_META[elements[0].index];
                if (clicked?.key) toggleFilterRef.current("sentiment", clicked.key);
              }
            },
            plugins: { legend: { display: false } },
          },
        });
      } else {
        const ch = sentimentChartInstance.current;
        ch.data.labels = labels;
        ch.data.datasets[0].data = values;
        ch.data.datasets[0].backgroundColor = colors;
        ch.data.datasets[0].offset = offsets;
        ch.update();
      }
    }

    // ── 5. Biểu đồ cột chồng (Stacked Bar): Tình trạng xử lý Ticket theo Kênh (thay thế phần trùng cảm xúc!) ──
    if (statusChannelChartRef.current) {
      const list = metrics.status_by_channel || [];
      const labels = list.length > 0 ? list.map((item) => item.label) : ["Chưa có dữ liệu"];
      const datasets = STATUS_SERIES.map((st) => ({
        label: st.label,
        data: list.length > 0 ? list.map((item) => item[st.key] || 0) : [0],
        backgroundColor: fStatus && fStatus !== st.key ? hexToRgba(st.color, 0.22) : st.color,
        borderRadius: 4,
        maxBarThickness: 42,
      }));

      if (!statusChannelChartInstance.current) {
        const ctx = statusChannelChartRef.current.getContext("2d");
        statusChannelChartInstance.current = new window.Chart(ctx, {
          type: "bar",
          data: { labels, datasets },
          options: {
            responsive: true,
            maintainAspectRatio: false,
            animation: { duration: 260 },
            onHover: (event, elements) => {
              if (event.native?.target) {
                event.native.target.style.cursor = elements.length > 0 ? "pointer" : "default";
              }
            },
            onClick: (_event, elements) => {
              if (elements.length > 0) {
                const dsIdx = elements[0].datasetIndex;
                const clickedStatus = STATUS_SERIES[dsIdx]?.key;
                if (clickedStatus) toggleFilterRef.current("status", clickedStatus);
              }
            },
            plugins: { legend: { display: false } },
            scales: {
              x: {
                stacked: true,
                grid: { display: false },
                ticks: { color: "#94A3B8", font: { family: "Inter", size: 11 } },
              },
              y: {
                stacked: true,
                beginAtZero: true,
                grid: { color: "rgba(255,255,255,0.04)" },
                ticks: { color: "#94A3B8", precision: 0, font: { family: "Inter", size: 11 } },
              },
            },
          },
        });
      } else {
        const ch = statusChannelChartInstance.current;
        ch.data.labels = labels;
        datasets.forEach((ds, i) => {
          ch.data.datasets[i].data = ds.data;
          ch.data.datasets[i].backgroundColor = ds.backgroundColor;
        });
        ch.update();
      }
    }

    // Đồng bộ màu lưới, trục & viền doughnut theo chế độ Sáng/Tối hiện tại
    [msgChartInstance.current, peakChartInstance.current, statusChannelChartInstance.current].forEach((ch) => {
      if (!ch) return;
      if (ch.options?.scales?.x) {
        if (ch.options.scales.x.grid && ch.options.scales.x.grid.display !== false) {
          ch.options.scales.x.grid.color = gridColor;
        }
        if (ch.options.scales.x.ticks) ch.options.scales.x.ticks.color = tickColor;
      }
      if (ch.options?.scales?.y) {
        if (ch.options.scales.y.grid) ch.options.scales.y.grid.color = gridColor;
        if (ch.options.scales.y.ticks) ch.options.scales.y.ticks.color = tickColor;
      }
      ch.update("none");
    });
    [channelChartInstance.current, sentimentChartInstance.current].forEach((ch) => {
      if (!ch) return;
      if (ch.data?.datasets?.[0]) {
        ch.data.datasets[0].borderColor = doughnutBorder;
      }
      ch.update("none");
    });
  }, [metrics, themeVersion]);

  const activeChannels = metrics?.active_channels || [];
  const channelsBadgeText =
    activeChannels.length > 0
      ? `${activeChannels.length} kênh đang hoạt động: ${activeChannels.join(" · ")}`
      : "Chưa cấu hình kênh kết nối";

  const sentChartData = metrics?.ai_breakdown?.sentiment || { positive: 0, neutral: 0, negative: 0 };
  const totalSentChart = sentChartData.positive + sentChartData.neutral + sentChartData.negative;
  const pctPosChart = totalSentChart > 0 ? Math.round((sentChartData.positive / totalSentChart) * 100) : 0;
  const pctNeuChart = totalSentChart > 0 ? Math.round((sentChartData.neutral / totalSentChart) * 100) : 0;
  const pctNegChart = totalSentChart > 0 ? Math.round((sentChartData.negative / totalSentChart) * 100) : 0;

  const intentChartData = metrics?.ai_breakdown?.intent || { complaint: 0, consultation: 0 };
  const channelBreakdown = metrics?.channel_breakdown || [];
  const priorityConvos = metrics?.priority_conversations || [];
  const activeNegCount = metrics?.active_negative_count ?? 0;

  const heroStatClickable = {
    padding: "10px 12px",
    borderRadius: "var(--radius-sm)",
    cursor: "pointer",
    transition: "background 0.16s ease, border-color 0.16s ease",
    border: "1px solid transparent",
  };

  return (
    <div style={{ padding: "20px 24px", display: "flex", flexDirection: "column", gap: "18px", width: "100%", boxSizing: "border-box" }}>
      {/* ═══ 1. THANH TỔNG QUAN TRÊN CÙNG (HERO BANNER — ĐIỀU HƯỚNG ĐÚNG TRANG ĐÍCH) ═══ */}
      <div
        className="gc anim-in"
        style={{
          background: "var(--bg-panel)",
          border: "1px solid var(--border)",
          position: "relative",
          overflow: "hidden",
          padding: "24px 28px",
        }}
      >
        <div
          style={{
            position: "absolute",
            top: 0,
            right: 0,
            width: "320px",
            height: "100%",
            background: "radial-gradient(ellipse at top right, rgba(59,130,246,0.08), transparent 70%)",
            pointerEvents: "none",
          }}
        />

        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: "16px", flexWrap: "wrap", position: "relative", zIndex: 2 }}>
          <div>
            <div
              style={{
                display: "inline-flex",
                alignItems: "center",
                gap: "6px",
                padding: "4px 11px",
                borderRadius: "20px",
                background: "var(--emerald-subtle)",
                border: "1px solid rgba(16,185,129,0.22)",
                marginBottom: "12px",
              }}
            >
              <span style={{ width: "6px", height: "6px", borderRadius: "50%", background: "var(--emerald)" }} />
              <span style={{ fontSize: ".7rem", fontWeight: 600, color: "var(--emerald)" }}>
                {isLoading && !metrics ? "Đang kiểm tra trạng thái kênh..." : channelsBadgeText}
              </span>
            </div>
            <h2 style={{ fontSize: "1.45rem", fontWeight: 700, letterSpacing: "-.02em", color: "var(--text)", marginBottom: "6px" }}>
              Trung tâm điều phối Omnichannel
            </h2>
            <p style={{ fontSize: ".82rem", color: "var(--text-muted)", maxWidth: "680px", lineHeight: 1.5 }}>
              Nhấp vào từng ô số liệu để đi tới đúng màn hình quản lý tương ứng, hoặc nhấp trực tiếp trên biểu đồ để lọc chéo toàn bộ Dashboard.
            </p>
          </div>

          <div style={{ display: "flex", gap: "10px", alignItems: "center" }}>
            <button className="btn btn-secondary btn-sm" onClick={() => loadDashboardData(filters)} disabled={isLoading}>
              <i className={`fa-solid fa-arrows-rotate ${isLoading ? "fa-spin" : ""}`} /> Làm mới
            </button>
            <Link to={buildInboxUrl()} className="btn btn-primary btn-sm">
              <i className="fa-solid fa-inbox" /> Trực Inbox
            </Link>
          </div>
        </div>

        {/* 4 chỉ số nhanh — phân bổ liên kết đúng nghiệp vụ */}
        <div
          style={{
            display: "grid",
            gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))",
            gap: "12px",
            marginTop: "18px",
            paddingTop: "14px",
            borderTop: "1px solid var(--border-subtle)",
          }}
        >
          {/* Tổng hội thoại -> Trang Hội thoại */}
          <div
            style={heroStatClickable}
            onClick={() => navigate(buildInboxUrl())}
            onMouseEnter={(e) => { e.currentTarget.style.background = "var(--bg-card)"; e.currentTarget.style.borderColor = "var(--border)"; }}
            onMouseLeave={(e) => { e.currentTarget.style.background = "transparent"; e.currentTarget.style.borderColor = "transparent"; }}
            title="Mở Hộp thư hội thoại"
          >
            <div style={{ fontSize: ".68rem", color: "var(--text-dim)", fontWeight: 600, textTransform: "uppercase", letterSpacing: ".05em", display: "flex", justifyContent: "space-between" }}>
              <span>Tổng hội thoại</span>
              <i className="fa-solid fa-arrow-up-right-from-square" style={{ opacity: 0.55 }} />
            </div>
            <div style={{ fontSize: "1.45rem", fontWeight: 700, color: "var(--text)", marginTop: "4px" }}>
              {metrics?.conversations_total ?? 0}
            </div>
          </div>

          {/* Ticket cần xử lý -> Trang Ticket lọc sẵn 'Cần xử lý' */}
          <div
            style={heroStatClickable}
            onClick={() => navigate("/tickets?status=pending")}
            onMouseEnter={(e) => { e.currentTarget.style.background = "var(--bg-card)"; e.currentTarget.style.borderColor = "var(--border)"; }}
            onMouseLeave={(e) => { e.currentTarget.style.background = "transparent"; e.currentTarget.style.borderColor = "transparent"; }}
            title="Mở trang Quản lý Ticket (lọc Chưa xử lý & Đang xử lý)"
          >
            <div style={{ fontSize: ".68rem", color: "var(--text-dim)", fontWeight: 600, textTransform: "uppercase", letterSpacing: ".05em", display: "flex", justifyContent: "space-between" }}>
              <span>Ticket cần xử lý</span>
              <i className="fa-solid fa-arrow-up-right-from-square" style={{ opacity: 0.55 }} />
            </div>
            <div style={{ fontSize: "1.45rem", fontWeight: 700, color: "var(--amber)", marginTop: "4px" }}>
              {metrics?.tickets_need_action ?? 0}
              <span style={{ fontSize: ".72rem", fontWeight: 500, color: "var(--text-dim)", marginLeft: "6px" }}>
                ({metrics?.open ?? 0} chưa · {metrics?.in_progress ?? 0} đang xử lý)
              </span>
            </div>
          </div>

          {/* Tỷ lệ xử lý thành công -> Trang Ticket lọc sẵn 'Đã xử lý' */}
          <div
            style={heroStatClickable}
            onClick={() => navigate("/tickets?status=closed")}
            onMouseEnter={(e) => { e.currentTarget.style.background = "var(--bg-card)"; e.currentTarget.style.borderColor = "var(--border)"; }}
            onMouseLeave={(e) => { e.currentTarget.style.background = "transparent"; e.currentTarget.style.borderColor = "transparent"; }}
            title="Mở trang Quản lý Ticket (lọc Đã xử lý)"
          >
            <div style={{ fontSize: ".68rem", color: "var(--text-dim)", fontWeight: 600, textTransform: "uppercase", letterSpacing: ".05em", display: "flex", justifyContent: "space-between" }}>
              <span>Tỷ lệ xử lý thành công</span>
              <i className="fa-solid fa-arrow-up-right-from-square" style={{ opacity: 0.55 }} />
            </div>
            <div style={{ fontSize: "1.45rem", fontWeight: 700, color: "var(--accent-text)", marginTop: "4px" }}>
              {metrics?.resolved_rate_pct ?? 0}%
            </div>
          </div>

          {/* Độ tin cậy AI trung bình -> Chỉ số tổng hợp thuần (không link gượng sang Inbox) */}
          <div style={{ padding: "10px 12px", borderRadius: "var(--radius-sm)", border: "1px solid transparent" }}>
            <div style={{ fontSize: ".68rem", color: "var(--text-dim)", fontWeight: 600, textTransform: "uppercase", letterSpacing: ".05em" }}>
              Độ tin cậy AI trung bình
            </div>
            <div style={{ fontSize: "1.45rem", fontWeight: 700, color: "var(--emerald)", marginTop: "4px" }}>
              {metrics?.avg_ai_confidence_pct ? `${metrics.avg_ai_confidence_pct}%` : "—"}
              <span style={{ fontSize: ".7rem", fontWeight: 500, color: "var(--text-dim)", marginLeft: "6px" }}>
                ({metrics?.ai_breakdown?.analyzed_tickets_count ?? 0} mẫu AI)
              </span>
            </div>
          </div>
        </div>
      </div>

      {/* ═══ 2. HÀNG 4 THẺ KPI CHÍNH ═══ */}
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))", gap: "16px" }}>
        {/* KPI 1: Tổng tin nhắn trao đổi -> Hộp thư */}
        <div
          className="gc interactive-card"
          onClick={() => navigate(buildInboxUrl())}
          title="Nhấn để mở Hộp thư hội thoại"
        >
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start" }}>
            <div>
              <div style={{ fontSize: ".72rem", fontWeight: 600, color: "var(--text-dim)", textTransform: "uppercase" }}>
                Tổng tin nhắn trao đổi
              </div>
              <div style={{ fontSize: "1.8rem", fontWeight: 700, color: "var(--text)", letterSpacing: "-.02em", marginTop: "6px" }}>
                {metrics?.messages_total ?? 0}
              </div>
            </div>
            <div style={{ width: "36px", height: "36px", borderRadius: "var(--radius-sm)", background: "var(--accent-subtle)", display: "flex", alignItems: "center", justifyContent: "center", color: "var(--accent-text)" }}>
              <i className="fa-solid fa-comments" />
            </div>
          </div>
          <div style={{ display: "flex", alignItems: "center", gap: "8px", marginTop: "12px", fontSize: ".72rem", color: "var(--text-muted)" }}>
            <span><strong style={{ color: "#38BDF8" }}>{metrics?.messages_inbound ?? 0}</strong> khách gửi</span>
            <span>·</span>
            <span><strong style={{ color: "var(--emerald)" }}>{metrics?.messages_outbound ?? 0}</strong> phản hồi</span>
          </div>
        </div>

        {/* KPI 2: Khách hàng định danh -> Trang Khách hàng */}
        <div
          className="gc interactive-card"
          onClick={() => navigate("/customers")}
          title="Nhấn để mở danh sách Khách hàng"
        >
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start" }}>
            <div>
              <div style={{ fontSize: ".72rem", fontWeight: 600, color: "var(--text-dim)", textTransform: "uppercase" }}>
                Khách hàng định danh
              </div>
              <div style={{ fontSize: "1.8rem", fontWeight: 700, color: "var(--text)", letterSpacing: "-.02em", marginTop: "6px" }}>
                {metrics?.customers_total ?? 0}
              </div>
            </div>
            <div style={{ width: "36px", height: "36px", borderRadius: "var(--radius-sm)", background: "var(--cyan-subtle)", display: "flex", alignItems: "center", justifyContent: "center", color: "var(--cyan)" }}>
              <i className="fa-solid fa-users" />
            </div>
          </div>
          <div style={{ display: "flex", alignItems: "center", gap: "6px", marginTop: "12px", fontSize: ".72rem", color: "var(--text-muted)" }}>
            <i className="fa-solid fa-link" style={{ fontSize: ".68rem" }} />
            <span>{metrics?.channel_identities_total ?? 0} định danh kênh kết nối</span>
          </div>
        </div>

        {/* KPI 3: Cảnh báo cảm xúc AI -> Hộp thư lọc cảm xúc Tiêu cực */}
        <div
          className="gc interactive-card"
          onClick={() => navigate(buildInboxUrl({ sentiment: "negative", status: "pending" }))}
          title="Nhấn để lọc ngay các hội thoại đang có cảm xúc Tiêu cực"
        >
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start" }}>
            <div>
              <div style={{ fontSize: ".72rem", fontWeight: 600, color: "var(--text-dim)", textTransform: "uppercase" }}>
                Cảnh báo cảm xúc AI
              </div>
              <div
                style={{
                  fontSize: "1.8rem",
                  fontWeight: 700,
                  color: activeNegCount > 0 ? "#EF4444" : "var(--emerald)",
                  letterSpacing: "-.02em",
                  marginTop: "6px",
                }}
              >
                {activeNegCount}
              </div>
            </div>
            <div
              style={{
                width: "36px",
                height: "36px",
                borderRadius: "var(--radius-sm)",
                background: activeNegCount > 0 ? "rgba(239, 68, 68, 0.16)" : "var(--emerald-subtle)",
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
                color: activeNegCount > 0 ? "#EF4444" : "var(--emerald)",
              }}
            >
              <i className="fa-solid fa-face-angry" />
            </div>
          </div>
          <div style={{ display: "flex", alignItems: "center", gap: "6px", marginTop: "12px", fontSize: ".72rem", color: activeNegCount > 0 ? "#F87171" : "var(--emerald)" }}>
            <span>
              {activeNegCount > 0
                ? "😡 Nhấn để lọc hội thoại tiêu cực chưa đóng"
                : "✓ Hiện không có ca tiêu cực tồn đọng"}
            </span>
          </div>
        </div>

        {/* KPI 4: Thời gian phản hồi trung bình (SLA) -> Trang Ticket */}
        <div
          className="gc interactive-card"
          onClick={() => navigate("/tickets")}
          title="Nhấn để mở danh sách Ticket hỗ trợ"
        >
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start" }}>
            <div>
              <div style={{ fontSize: ".72rem", fontWeight: 600, color: "var(--text-dim)", textTransform: "uppercase" }}>
                Thời gian phản hồi TB (SLA)
              </div>
              <div style={{ fontSize: "1.8rem", fontWeight: 700, color: "var(--text)", letterSpacing: "-.02em", marginTop: "6px" }}>
                {formatResponseTime(metrics?.avg_response_seconds)}
              </div>
            </div>
            <div style={{ width: "36px", height: "36px", borderRadius: "var(--radius-sm)", background: "var(--amber-subtle)", display: "flex", alignItems: "center", justifyContent: "center", color: "var(--amber)" }}>
              <i className="fa-solid fa-stopwatch" />
            </div>
          </div>
          <div style={{ display: "flex", alignItems: "center", gap: "6px", marginTop: "12px", fontSize: ".72rem", color: "var(--text-muted)" }}>
            <i className="fa-solid fa-bolt" style={{ color: "var(--amber)" }} />
            <span>
              {metrics?.response_sample_count
                ? `Đo trên ${metrics.response_sample_count} lượt phản hồi thực tế`
                : "Tự tính khi có lượt phản hồi từ nhân viên"}
            </span>
          </div>
        </div>
      </div>

      {/* ═══ THANH BỘ LỌC CHÉO TABLEAU ═══ */}
      {hasAnyFilter && (
        <div
          className="gc"
          style={{
            padding: "10px 16px",
            background: "rgba(59, 130, 246, 0.08)",
            border: "1px solid rgba(59, 130, 246, 0.3)",
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            gap: "12px",
            flexWrap: "wrap",
          }}
        >
          <div style={{ display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap", fontSize: ".76rem" }}>
            <span style={{ fontWeight: 700, color: "var(--accent-text)", display: "inline-flex", alignItems: "center", gap: "6px" }}>
              <i className="fa-solid fa-filter" /> Đang lọc chéo biểu đồ:
            </span>

            {filters.platform && (
              <span className="pill pill-progress" style={{ display: "inline-flex", alignItems: "center", gap: "6px" }}>
                Kênh: {getPlatformIcon(filters.platform).label}
                <button type="button" onClick={() => toggleFilter("platform", filters.platform)} style={{ background: "none", border: "none", color: "inherit", cursor: "pointer", padding: 0, fontWeight: 700 }}>×</button>
              </span>
            )}

            {filters.sentiment && (
              <span
                className={`pill ${filters.sentiment === "negative" ? "pill-neg" : filters.sentiment === "positive" ? "pill-closed" : "pill-neu"}`}
                style={{ display: "inline-flex", alignItems: "center", gap: "6px" }}
              >
                Cảm xúc: {SENTIMENT_META.find((m) => m.key === filters.sentiment)?.label || filters.sentiment}
                <button type="button" onClick={() => toggleFilter("sentiment", filters.sentiment)} style={{ background: "none", border: "none", color: "inherit", cursor: "pointer", padding: 0, fontWeight: 700 }}>×</button>
              </span>
            )}

            {filters.status && (
              <span
                className={`pill ${filters.status === "open" ? "pill-open" : filters.status === "in_progress" ? "pill-progress" : "pill-closed"}`}
                style={{ display: "inline-flex", alignItems: "center", gap: "6px" }}
              >
                Trạng thái: {STATUS_SERIES.find((s) => s.key === filters.status)?.label || filters.status}
                <button type="button" onClick={() => toggleFilter("status", filters.status)} style={{ background: "none", border: "none", color: "inherit", cursor: "pointer", padding: 0, fontWeight: 700 }}>×</button>
              </span>
            )}

            {filters.intent && (
              <span className="pill pill-open" style={{ display: "inline-flex", alignItems: "center", gap: "6px" }}>
                Phân loại: {filters.intent === "complaint" ? "⚠️ Khiếu nại" : "🎧 Tư vấn"}
                <button type="button" onClick={() => toggleFilter("intent", filters.intent)} style={{ background: "none", border: "none", color: "inherit", cursor: "pointer", padding: 0, fontWeight: 700 }}>×</button>
              </span>
            )}

            {filters.date && (
              <span className="pill pill-open" style={{ display: "inline-flex", alignItems: "center", gap: "6px" }}>
                Ngày: {filters.date}
                <button type="button" onClick={() => toggleFilter("date", filters.date)} style={{ background: "none", border: "none", color: "inherit", cursor: "pointer", padding: 0, fontWeight: 700 }}>×</button>
              </span>
            )}

            {filters.hour_slot !== "" && (
              <span className="pill pill-closed" style={{ display: "inline-flex", alignItems: "center", gap: "6px" }}>
                Khung giờ: {PEAK_SLOT_LABELS[Number(filters.hour_slot)] || filters.hour_slot}
                <button type="button" onClick={() => toggleFilter("hour_slot", filters.hour_slot)} style={{ background: "none", border: "none", color: "inherit", cursor: "pointer", padding: 0, fontWeight: 700 }}>×</button>
              </span>
            )}
          </div>

          <div style={{ display: "flex", alignItems: "center", gap: "8px" }}>
            <button type="button" className="btn btn-secondary btn-sm" onClick={clearAllFilters}>
              <i className="fa-solid fa-xmark" /> Xóa tất cả lọc
            </button>
            <button
              type="button"
              className="btn btn-primary btn-sm"
              onClick={() => navigate(buildInboxUrl())}
            >
              <i className="fa-solid fa-inbox" /> Xem trong Inbox →
            </button>
          </div>
        </div>
      )}

      {/* ═══ 3. HÀNG 2 BIỂU ĐỒ CHÍNH: LƯU LƯỢNG 7 NGÀY & KÊNH TƯƠNG TÁC ═══ */}
      <div style={{ display: "grid", gridTemplateColumns: "1.7fr 1fr", gap: "16px" }}>
        {/* Biểu đồ đường: Lưu lượng tin nhắn 7 ngày gần nhất */}
        <div className="gc">
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "16px", gap: "12px", flexWrap: "wrap" }}>
            <div>
              <div className="sec-title">Lưu lượng tin nhắn 7 ngày gần nhất</div>
              <div className="sec-sub">Nhấp vào 1 ngày trên biểu đồ để lọc chéo các biểu đồ khác</div>
            </div>
            <div style={{ display: "flex", gap: "14px", fontSize: ".72rem", color: "var(--text-muted)" }}>
              <span style={{ display: "inline-flex", alignItems: "center", gap: "5px" }}>
                <span style={{ width: "10px", height: "3px", background: "#3B82F6", borderRadius: "2px" }} /> Tin khách gửi
              </span>
              <span style={{ display: "inline-flex", alignItems: "center", gap: "5px" }}>
                <span style={{ width: "10px", height: "3px", background: "#10B981", borderRadius: "2px" }} /> Nhân viên trả lời
              </span>
            </div>
          </div>
          <div style={{ height: "230px", position: "relative" }}>
            <canvas ref={msgChartRef} />
          </div>
        </div>

        {/* Biểu đồ tròn: Tỷ lệ theo Kênh tương tác */}
        <div className="gc" style={{ display: "flex", flexDirection: "column", justifyContent: "space-between" }}>
          <div style={{ marginBottom: "14px" }}>
            <div className="sec-title">Kênh tương tác</div>
            <div className="sec-sub">Nhấp vào kênh (VD: Facebook) để lọc toàn bộ Dashboard</div>
          </div>
          <div style={{ height: "155px", position: "relative", display: "flex", alignItems: "center", justifyContent: "center" }}>
            <canvas ref={channelChartRef} />
          </div>
          <div style={{ marginTop: "14px", display: "grid", gridTemplateColumns: "repeat(2, 1fr)", gap: "6px 10px" }}>
            {channelBreakdown.length === 0 ? (
              <div style={{ gridColumn: "1 / -1", fontSize: ".74rem", color: "var(--text-dim)", textAlign: "center" }}>
                Không có hội thoại phù hợp bộ lọc
              </div>
            ) : (
              channelBreakdown.map((item) => {
                const isSelected = filters.platform === item.key;
                const isDimmed = Boolean(filters.platform) && !isSelected;
                return (
                  <div
                    key={item.key}
                    onClick={() => toggleFilter("platform", item.key)}
                    title={`Nhấp để ${isSelected ? "bỏ lọc" : "lọc theo"} ${item.label}`}
                    style={{
                      display: "flex",
                      alignItems: "center",
                      justifyContent: "space-between",
                      fontSize: ".73rem",
                      padding: "4px 7px",
                      borderRadius: "6px",
                      cursor: "pointer",
                      background: isSelected ? "rgba(59, 130, 246, 0.14)" : "transparent",
                      border: `1px solid ${isSelected ? "rgba(59, 130, 246, 0.4)" : "transparent"}`,
                      opacity: isDimmed ? 0.45 : 1,
                      transition: "all 0.16s ease",
                    }}
                  >
                    <span style={{ display: "flex", alignItems: "center", gap: "6px", color: isSelected ? "var(--text)" : "var(--text-muted)", fontWeight: isSelected ? 600 : 400 }}>
                      <span style={{ width: "8px", height: "8px", borderRadius: "50%", background: item.color, flexShrink: 0 }} />
                      {item.label}
                    </span>
                    <span style={{ fontWeight: 600, color: "var(--text)" }}>
                      {item.count} <span style={{ color: "var(--text-dim)", fontWeight: 500 }}>({item.pct}%)</span>
                    </span>
                  </div>
                );
              })
            )}
          </div>
        </div>
      </div>

      {/* ═══ 4. HÀNG BIỂU ĐỒ VẬN HÀNH & CẢM XÚC AI: PEAK HOURS + DOUGHNUT CẢM XÚC ═══ */}
      <div style={{ display: "grid", gridTemplateColumns: "1.7fr 1fr", gap: "16px" }}>
        {/* Biểu đồ cột: Khung giờ cao điểm khách nhắn tin */}
        <div className="gc">
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "16px", gap: "12px", flexWrap: "wrap" }}>
            <div>
              <div className="sec-title">Khung giờ cao điểm khách nhắn tin (Peak Hours)</div>
              <div className="sec-sub">Nhấp vào 1 khung giờ để lọc các kênh và cảm xúc tương ứng khung giờ đó</div>
            </div>
            <span
              style={{
                fontSize: ".72rem",
                padding: "4px 10px",
                borderRadius: "6px",
                background: "rgba(245, 158, 11, 0.14)",
                color: "#F59E0B",
                border: "1px solid rgba(245, 158, 11, 0.28)",
                fontWeight: 600,
              }}
            >
              <i className="fa-solid fa-fire" style={{ marginRight: "5px" }} />
              Cao điểm: {metrics?.peak_hours?.busiest_slot || "—"}
            </span>
          </div>
          <div style={{ height: "220px", position: "relative" }}>
            <canvas ref={peakChartRef} />
          </div>
        </div>

        {/* Biểu đồ tròn: Tỷ lệ Cảm xúc khách hàng AI */}
        <div className="gc" style={{ display: "flex", flexDirection: "column", justifyContent: "space-between" }}>
          <div style={{ marginBottom: "14px" }}>
            <div className="sec-title">Tỷ lệ Cảm xúc khách hàng (AI)</div>
            <div className="sec-sub">Nhấp vào 1 cảm xúc để lọc toàn bộ biểu đồ theo cảm xúc đó</div>
          </div>
          <div style={{ height: "155px", position: "relative", display: "flex", alignItems: "center", justifyContent: "center" }}>
            <canvas ref={sentimentChartRef} />
          </div>
          <div style={{ marginTop: "14px", display: "flex", flexDirection: "column", gap: "4px" }}>
            {[
              { key: "positive", label: "😊 Tích cực", count: sentChartData.positive, pct: pctPosChart, color: "#10B981" },
              { key: "neutral", label: "😐 Trung tính", count: sentChartData.neutral, pct: pctNeuChart, color: "#F59E0B" },
              { key: "negative", label: "😡 Tiêu cực", count: sentChartData.negative, pct: pctNegChart, color: "#EF4444" },
            ].map((item) => {
              const isSelected = filters.sentiment === item.key;
              const isDimmed = Boolean(filters.sentiment) && !isSelected;
              return (
                <div
                  key={item.key}
                  onClick={() => toggleFilter("sentiment", item.key)}
                  title={`Nhấp để ${isSelected ? "bỏ lọc" : "lọc theo"} ${item.label}`}
                  style={{
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "space-between",
                    fontSize: ".74rem",
                    padding: "4px 8px",
                    borderRadius: "6px",
                    cursor: "pointer",
                    background: isSelected ? "rgba(59, 130, 246, 0.14)" : "transparent",
                    border: `1px solid ${isSelected ? "rgba(59, 130, 246, 0.4)" : "transparent"}`,
                    opacity: isDimmed ? 0.45 : 1,
                    transition: "all 0.16s ease",
                  }}
                >
                  <span style={{ display: "flex", alignItems: "center", gap: "6px", color: isSelected ? "var(--text)" : "var(--text-muted)", fontWeight: isSelected ? 600 : 400 }}>
                    <span style={{ width: "8px", height: "8px", borderRadius: "50%", background: item.color }} />
                    {item.label}
                  </span>
                  <span style={{ fontWeight: 600, color: "var(--text)" }}>
                    {item.count} <span style={{ color: "var(--text-dim)", fontWeight: 500 }}>({item.pct}%)</span>
                  </span>
                </div>
              );
            })}
          </div>
        </div>
      </div>

      {/* ═══ 5. BIỂU ĐỒ TÌNH TRẠNG TICKET THEO KÊNH (THAY PHẦN TRÙNG CẢM XÚC) & HỘI THOẠI ƯU TIÊN ═══ */}
      <div style={{ display: "grid", gridTemplateColumns: "1.15fr 1fr", gap: "16px" }}>
        {/* Khối trái: Biểu đồ cột chồng Tình trạng xử lý Ticket theo Kênh + nút lọc nhanh Khiếu nại/Tư vấn */}
        <div className="gc" style={{ display: "flex", flexDirection: "column", justifyContent: "space-between", gap: "14px" }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: "10px", flexWrap: "wrap" }}>
            <div>
              <div className="sec-title">Tiến độ xử lý Ticket theo Kênh</div>
              <div className="sec-sub">Nhấp vào màu trạng thái (Chưa / Đang / Đã xử lý) để lọc chéo toàn Dashboard</div>
            </div>
            {/* Nút lọc nhanh Khiếu nại vs Tư vấn gọn ngay trên góc */}
            <div style={{ display: "flex", gap: "6px", flexWrap: "wrap" }}>
              <button
                type="button"
                className={`ftab ${filters.intent === "complaint" ? "active" : ""}`}
                onClick={() => toggleFilter("intent", "complaint")}
                title="Lọc chéo theo Khiếu nại"
              >
                <i className="fa-solid fa-triangle-exclamation" style={{ color: "#EF4444" }} />
                Khiếu nại ({intentChartData.complaint})
              </button>
              <button
                type="button"
                className={`ftab ${filters.intent === "consultation" ? "active" : ""}`}
                onClick={() => toggleFilter("intent", "consultation")}
                title="Lọc chéo theo Tư vấn"
              >
                <i className="fa-solid fa-headset" style={{ color: "#38BDF8" }} />
                Tư vấn ({intentChartData.consultation})
              </button>
            </div>
          </div>

          <div style={{ height: "205px", position: "relative" }}>
            <canvas ref={statusChannelChartRef} />
          </div>

          {/* Chú thích tương tác lọc theo 3 trạng thái */}
          <div style={{ display: "flex", alignItems: "center", justifyContent: "center", gap: "10px", flexWrap: "wrap" }}>
            {STATUS_SERIES.map((st) => {
              const isSelected = filters.status === st.key;
              const isDimmed = Boolean(filters.status) && !isSelected;
              return (
                <button
                  key={st.key}
                  type="button"
                  onClick={() => toggleFilter("status", st.key)}
                  style={{
                    display: "inline-flex",
                    alignItems: "center",
                    gap: "6px",
                    padding: "4px 10px",
                    borderRadius: "6px",
                    fontSize: ".73rem",
                    cursor: "pointer",
                    background: isSelected ? "rgba(59, 130, 246, 0.14)" : "transparent",
                    border: `1px solid ${isSelected ? "rgba(59, 130, 246, 0.4)" : "var(--border-subtle)"}`,
                    color: isSelected ? "var(--text)" : "var(--text-muted)",
                    fontWeight: isSelected ? 600 : 500,
                    opacity: isDimmed ? 0.45 : 1,
                    transition: "all 0.16s ease",
                  }}
                >
                  <span style={{ width: "8px", height: "8px", borderRadius: "50%", background: st.color }} />
                  {st.label}
                </button>
              );
            })}
          </div>
        </div>

        {/* Khối phải: Hội thoại cần ưu tiên xử lý & Thao tác nhanh */}
        <div className="gc" style={{ display: "flex", flexDirection: "column", justifyContent: "space-between", gap: "14px" }}>
          <div>
            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: "12px" }}>
              <div>
                <div className="sec-title">Hội thoại cần ưu tiên xử lý</div>
                <div className="sec-sub">Các phiên đang mở có cảm xúc tiêu cực hoặc khiếu nại</div>
              </div>
              <Link to={buildInboxUrl({ sentiment: "negative" })} style={{ fontSize: ".74rem", color: "var(--accent-text)", fontWeight: 600 }}>
                Mở Inbox →
              </Link>
            </div>

            {priorityConvos.length === 0 ? (
              <div
                style={{
                  padding: "26px 16px",
                  textAlign: "center",
                  background: "var(--bg-card)",
                  borderRadius: "var(--radius-sm)",
                  border: "1px solid var(--border-subtle)",
                  color: "var(--text-dim)",
                  fontSize: ".8rem",
                }}
              >
                <i className="fa-solid fa-circle-check" style={{ color: "var(--emerald)", fontSize: "1.2rem", marginBottom: "8px", display: "block" }} />
                Không có hội thoại tiêu cực / khiếu nại tồn đọng trong phạm vi đang lọc!
              </div>
            ) : (
              <div style={{ display: "flex", flexDirection: "column", gap: "8px" }}>
                {priorityConvos.map((item) => {
                  const p = getPlatformIcon(item.platform);
                  const isNeg = item.sentiment === "Tiêu cực";
                  return (
                    <div
                      key={item.conversation_id}
                      onClick={() => navigate(`/conversations?convo=${item.conversation_id}`)}
                      style={{
                        display: "flex",
                        alignItems: "center",
                        justifyContent: "space-between",
                        gap: "12px",
                        padding: "10px 12px",
                        background: "var(--bg-card)",
                        borderRadius: "var(--radius-sm)",
                        border: "1px solid var(--border-subtle)",
                        cursor: "pointer",
                      }}
                    >
                      <div style={{ minWidth: 0, flex: 1 }}>
                        <div style={{ display: "flex", alignItems: "center", gap: "7px", fontSize: ".8rem", fontWeight: 600, color: "var(--text)" }}>
                          <i className={p.icon} style={{ color: p.color, flexShrink: 0 }} />
                          <span style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                            {item.customer_name}
                          </span>
                          <span style={{ fontSize: ".68rem", color: "var(--text-dim)", fontWeight: 500 }}>
                            #TK-{item.ticket_id}
                          </span>
                        </div>
                        <div
                          style={{
                            fontSize: ".72rem",
                            color: "var(--text-muted)",
                            marginTop: "3px",
                            overflow: "hidden",
                            textOverflow: "ellipsis",
                            whiteSpace: "nowrap",
                          }}
                          title={item.reason}
                        >
                          {item.reason}
                        </div>
                      </div>
                      <div style={{ display: "flex", alignItems: "center", gap: "6px", flexShrink: 0 }}>
                        <span
                          className={`pill ${isNeg ? "pill-neg" : "pill-open"}`}
                          style={{ fontSize: ".66rem", padding: "2px 8px" }}
                        >
                          {isNeg ? "😡 Tiêu cực" : "⚠️ Khiếu nại"}
                        </span>
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </div>

          <div style={{ display: "grid", gridTemplateColumns: "repeat(3, 1fr)", gap: "8px", paddingTop: "10px", borderTop: "1px solid var(--border-subtle)" }}>
            <Link to={buildInboxUrl()} className="btn btn-secondary btn-sm" style={{ justifyContent: "center" }}>
              <i className="fa-solid fa-inbox" style={{ color: "var(--accent-text)" }} /> Hộp thư
            </Link>
            <Link to="/tickets" className="btn btn-secondary btn-sm" style={{ justifyContent: "center" }}>
              <i className="fa-solid fa-ticket" style={{ color: "var(--amber)" }} /> Ticket ({metrics?.total ?? 0})
            </Link>
            <Link to="/customers" className="btn btn-secondary btn-sm" style={{ justifyContent: "center" }}>
              <i className="fa-solid fa-users" style={{ color: "var(--cyan)" }} /> Khách hàng
            </Link>
          </div>
        </div>
      </div>
    </div>
  );
}

export default DashboardPage;
