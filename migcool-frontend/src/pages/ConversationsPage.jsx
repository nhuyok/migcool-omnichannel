import { useCallback, useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import {
  getAIAnalysisByTicket,
  getConversationMessages,
  getConversations,
  getCustomers,
  getTickets,
  sendConversationMessage,
  updateTicket,
} from "../services/api";

function getTicketStatusBadge(status) {
  switch ((status || "open").toLowerCase()) {
    case "in_progress":
      return { label: "Đang xử lý", className: "pill-progress" };
    case "resolved":
    case "closed":
      return { label: "Đã xử lý", className: "pill-closed" };
    default:
      return { label: "Chưa xử lý", className: "pill-open" };
  }
}

function getUrgencyBadge(urgency) {
  switch ((urgency || "medium").toLowerCase()) {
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

function normalizeSentimentKey(val) {
  const s = (val || "").toLowerCase();
  if (s.includes("tiêu cực") || s.includes("negative")) return "negative";
  if (s.includes("tích cực") || s.includes("positive")) return "positive";
  if (s.includes("trung tính") || s.includes("neutral")) return "neutral";
  return "";
}

function normalizeIntentKey(val) {
  const s = (val || "").toLowerCase();
  if (s.includes("khiếu nại") || s.includes("complaint")) return "complaint";
  if (s.includes("tư vấn") || s.includes("consultation")) return "consultation";
  return "";
}

function IconDropdown({ value, options, onChange, ariaLabel }) {
  const [open, setOpen] = useState(false);
  const boxRef = useRef(null);

  useEffect(() => {
    if (!open) return;
    const handleOutside = (e) => {
      if (boxRef.current && !boxRef.current.contains(e.target)) {
        setOpen(false);
      }
    };
    document.addEventListener("mousedown", handleOutside);
    return () => document.removeEventListener("mousedown", handleOutside);
  }, [open]);

  const activeOpt = options.find((o) => o.value === value) || options[0];
  const isFiltered = value !== "all";

  return (
    <div ref={boxRef} style={{ position: "relative", minWidth: 0 }}>
      <button
        type="button"
        aria-label={ariaLabel}
        onClick={() => setOpen((prev) => !prev)}
        style={{
          width: "100%",
          background: "var(--bg-card)",
          border: `1px solid ${open || isFiltered ? "var(--accent)" : "var(--border)"}`,
          borderRadius: "var(--radius-sm)",
          padding: "6px 9px",
          fontSize: ".73rem",
          color: "var(--text)",
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          gap: "6px",
          cursor: "pointer",
          transition: "border-color 0.15s ease",
        }}
      >
        <span style={{ display: "inline-flex", alignItems: "center", gap: "6px", minWidth: 0, overflow: "hidden" }}>
          {activeOpt?.icon ? (
            <i className={activeOpt.icon} style={{ color: activeOpt.color || "var(--text-muted)", fontSize: ".78rem", flexShrink: 0 }} />
          ) : activeOpt?.dot ? (
            <span style={{ width: "7px", height: "7px", borderRadius: "50%", background: activeOpt.dot, flexShrink: 0 }} />
          ) : null}
          <span style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap", fontWeight: isFiltered ? 600 : 500 }}>
            {activeOpt?.label}
          </span>
        </span>
        <i
          className="fa-solid fa-chevron-down"
          style={{
            fontSize: ".62rem",
            color: "var(--text-dim)",
            flexShrink: 0,
            transform: open ? "rotate(180deg)" : "none",
            transition: "transform 0.15s ease",
          }}
        />
      </button>

      {open && (
        <div
          style={{
            position: "absolute",
            top: "calc(100% + 4px)",
            left: 0,
            right: 0,
            minWidth: "152px",
            background: "var(--bg-panel)",
            border: "1px solid var(--border)",
            borderRadius: "var(--radius-sm)",
            boxShadow: "0 10px 28px rgba(0, 0, 0, 0.45)",
            padding: "4px",
            zIndex: 40,
            display: "flex",
            flexDirection: "column",
            gap: "2px",
          }}
        >
          {options.map((opt) => {
            const selected = opt.value === value;
            return (
              <button
                key={opt.value}
                type="button"
                onClick={() => {
                  onChange(opt.value);
                  setOpen(false);
                }}
                style={{
                  width: "100%",
                  textAlign: "left",
                  border: "none",
                  borderRadius: "5px",
                  padding: "6px 8px",
                  fontSize: ".74rem",
                  background: selected ? "rgba(59, 130, 246, 0.16)" : "transparent",
                  color: selected ? "var(--text)" : "var(--text-muted)",
                  fontWeight: selected ? 600 : 400,
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "space-between",
                  gap: "8px",
                  cursor: "pointer",
                }}
                onMouseEnter={(e) => { if (!selected) e.currentTarget.style.background = "var(--bg-card)"; }}
                onMouseLeave={(e) => { if (!selected) e.currentTarget.style.background = "transparent"; }}
              >
                <span style={{ display: "inline-flex", alignItems: "center", gap: "7px", minWidth: 0 }}>
                  {opt.icon ? (
                    <i className={opt.icon} style={{ color: opt.color || "var(--text-muted)", width: "14px", textAlign: "center", flexShrink: 0 }} />
                  ) : opt.dot ? (
                    <span style={{ width: "8px", height: "8px", borderRadius: "50%", background: opt.dot, marginLeft: "3px", marginRight: "3px", flexShrink: 0 }} />
                  ) : null}
                  <span style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{opt.label}</span>
                </span>
                {selected && <i className="fa-solid fa-check" style={{ fontSize: ".66rem", color: "var(--accent-text)", flexShrink: 0 }} />}
              </button>
            );
          })}
        </div>
      )}
    </div>
  );
}

function getPlatformInfo(p) {
  switch ((p || "").toLowerCase()) {
    case "facebook":
      return { name: "Facebook", icon: "fa-brands fa-facebook", color: "#3B82F6" };
    case "zalo":
      return { name: "Zalo", icon: "fa-solid fa-comment-dots", color: "#06B6D4" };
    case "tiktok":
    case "tiktok_shop":
      return { name: "TikTok Shop", icon: "fa-brands fa-tiktok", color: "#F43F5E" };
    case "shopee":
      return { name: "Shopee", icon: "fa-solid fa-bag-shopping", color: "#F97316" };
    case "telegram":
      return { name: "Telegram", icon: "fa-brands fa-telegram", color: "#38BDF8" };
    case "instagram":
      return { name: "Instagram", icon: "fa-brands fa-instagram", color: "#EC4899" };
    default:
      return { name: "Website", icon: "fa-solid fa-globe", color: "#94A3B8" };
  }
}

function renderBubbleContent(content) {
  if (!content) return null;

  // 1. Kiểm tra hình ảnh [Hình ảnh: URL] hoặc [Nhãn dán: URL]
  const imgMatch = content.match(/\[(?:Hình ảnh|Nhãn dán):\s*(https?:\/\/[^\]\s]+)\]/i);
  if (imgMatch) {
    const imgUrl = imgMatch[1];
    const textAfter = content.replace(imgMatch[0], "").trim();
    return (
      <div style={{ display: "flex", flexDirection: "column", gap: "6px" }}>
        <a href={imgUrl} target="_blank" rel="noopener noreferrer" title="Nhấn để xem ảnh gốc">
          <img
            src={imgUrl}
            alt="Media từ khách hàng"
            style={{
              maxWidth: "260px",
              maxHeight: "240px",
              borderRadius: "8px",
              objectFit: "cover",
              display: "block",
              border: "1px solid rgba(255, 255, 255, 0.15)",
              cursor: "pointer",
            }}
          />
        </a>
        {textAfter && <div>{textAfter}</div>}
      </div>
    );
  }

  // 2. Nhãn dán / Sticker không URL: [Nhãn dán 🔥]
  const stickerMatch = content.match(/^\[Nhãn dán\s*([^\]]*)\]$/i);
  if (stickerMatch) {
    const emoji = stickerMatch[1].trim();
    return (
      <div style={{ display: "flex", alignItems: "center", gap: "6px" }}>
        <span style={{ fontSize: "1.6rem" }}>{emoji || "🏷️"}</span>
        <span style={{ fontSize: ".72rem", color: "var(--text-dim)" }}>(Nhãn dán)</span>
      </div>
    );
  }

  return content;
}

const READ_MSG_STORAGE_KEY = "migcool_inbox_read_v1";

function loadReadMap() {
  try {
    const raw = window.localStorage.getItem(READ_MSG_STORAGE_KEY);
    return raw ? JSON.parse(raw) : {};
  } catch {
    return {};
  }
}

function saveReadMap(map) {
  try {
    window.localStorage.setItem(READ_MSG_STORAGE_KEY, JSON.stringify(map));
  } catch {
    // ignore storage errors
  }
}

function ConversationsPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const [allConvos, setAllConvos] = useState([]);
  const [platformFilter, setPlatformFilter] = useState(searchParams.get("platform") || "all");
  const [statusFilter, setStatusFilter] = useState(searchParams.get("status") || "all");
  const [intentFilter, setIntentFilter] = useState(searchParams.get("intent") || "all");
  const [urgencyFilter, setUrgencyFilter] = useState(searchParams.get("urgency") || "all");
  const [sentimentFilter, setSentimentFilter] = useState(searchParams.get("sentiment") || "all");
  const [searchQuery, setSearchQuery] = useState("");
  const [curConvoId, setCurConvoId] = useState(() => {
    const cid = searchParams.get("convo");
    return cid ? Number(cid) : null;
  });
  const [curConvoData, setCurConvoData] = useState(null);
  const [messages, setMessages] = useState([]);
  const [aiAnalysis, setAiAnalysis] = useState(null);
  const [replyText, setReplyText] = useState("");
  const [isLoading, setIsLoading] = useState(true);
  const [isSending, setIsSending] = useState(false);
  const [readMap, setReadMap] = useState(() => loadReadMap());
  const [poppingIds, setPoppingIds] = useState({});

  const streamEndRef = useRef(null);
  const isFirstLoadRef = useRef(true);
  const loadedConvoIdRef = useRef(null);
  const prevLastMsgIdRef = useRef({});
  const allConvosRef = useRef([]);

  const markConvoAsRead = useCallback((convoId, lastMsgId) => {
    if (!convoId || !lastMsgId) return;
    setReadMap((prev) => {
      if ((prev[convoId] || 0) >= lastMsgId) return prev;
      const next = { ...prev, [convoId]: lastMsgId };
      saveReadMap(next);
      return next;
    });
  }, []);

  // Đồng bộ URL query params khi điều hướng từ Dashboard / Tickets / Khách hàng sang Inbox
  useEffect(() => {
    const p = searchParams.get("platform");
    const st = searchParams.get("status");
    const it = searchParams.get("intent");
    const ur = searchParams.get("urgency");
    const se = searchParams.get("sentiment");
    const cid = searchParams.get("convo");
    if (p) setPlatformFilter(p.toLowerCase());
    if (st) setStatusFilter(st.toLowerCase());
    if (it) setIntentFilter(it.toLowerCase());
    if (ur) setUrgencyFilter(ur.toLowerCase());
    if (se) setSentimentFilter(se.toLowerCase());
    if (cid) setCurConvoId(Number(cid));
  }, [searchParams]);

  const loadInbox = useCallback(async (preserveSelection = false) => {
    try {
      const [cRes, custRes, tRes] = await Promise.all([
        getConversations().catch(() => []),
        getCustomers().catch(() => []),
        getTickets({ page_size: 100 }).catch(() => []),
      ]);

      const convos = cRes.results || cRes || [];
      const customers = custRes.results || custRes || [];
      const tickets = tRes.results || tRes || [];

      const custMap = {};
      customers.forEach((c) => (custMap[c.id] = c));

      const ticketMap = {};
      tickets.forEach((t) => (ticketMap[t.id] = t));

      const merged = convos
        .map((cv) => {
          const t = ticketMap[cv.ticket] || {};
          const c = custMap[t.customer] || {};
          return {
            ...cv,
            ticketObj: t,
            customerObj: c,
            customerName: c.name || "Khách hàng #" + cv.id,
            customerPhone: c.phone || "Chưa có SĐT",
            customerEmail: c.email || "Chưa có email",
            ticketTitle: t.title || "Yêu cầu hỗ trợ khách hàng",
            lastMessageId: cv.last_message_id || null,
            lastMessageDirection: cv.last_message_direction || "",
            lastMessagePreview: cv.last_message_preview || t.title || "Chưa có tin nhắn",
            ticketStatus: t.status || "open",
            ticketPriority: t.priority || "medium",
            latestAiIntent: t.latest_ai_intent || "",
            latestAiSentiment: t.latest_ai_sentiment || "",
            latestAiSubIntent: t.latest_ai_sub_intent || "",
            latestAiUrgency: t.latest_ai_urgency || t.priority || "medium",
          };
        })
        .sort((a, b) => {
          const ta = new Date(a.last_message_at || a.created_at || 0).getTime();
          const tb = new Date(b.last_message_at || b.created_at || 0).getTime();
          if (tb !== ta) return tb - ta;
          return (b.id || 0) - (a.id || 0);
        });

      // Phát hiện hội thoại vừa có tin nhắn mới đến -> bật hiệu ứng pop-up nổi lên đầu như Messenger
      const hadPrev = Object.keys(prevLastMsgIdRef.current).length > 0;
      const newlyPopped = {};
      merged.forEach((cv) => {
        const prevMsgId = prevLastMsgIdRef.current[cv.id];
        if (hadPrev && cv.lastMessageId && (prevMsgId === undefined || cv.lastMessageId > prevMsgId)) {
          newlyPopped[cv.id] = Date.now();
        }
        if (cv.lastMessageId) {
          prevLastMsgIdRef.current[cv.id] = cv.lastMessageId;
        }
      });

      if (Object.keys(newlyPopped).length > 0) {
        setPoppingIds((prev) => ({ ...prev, ...newlyPopped }));
        setTimeout(() => {
          setPoppingIds((prev) => {
            const copy = { ...prev };
            Object.keys(newlyPopped).forEach((k) => delete copy[k]);
            return copy;
          });
        }, 1200);
      }

      allConvosRef.current = merged;
      setAllConvos(merged);

      if (curConvoId) {
        const updatedCur = merged.find((item) => item.id === curConvoId);
        if (updatedCur) {
          setCurConvoData(updatedCur);
          if (updatedCur.lastMessageId) {
            markConvoAsRead(updatedCur.id, updatedCur.lastMessageId);
          }
        }
      } else if (!preserveSelection && merged.length > 0) {
        setCurConvoId(merged[0].id);
      }
    } catch (err) {
      console.error("Failed to load inbox data:", err);
    } finally {
      setIsLoading(false);
    }
  }, [curConvoId, markConvoAsRead]);

  useEffect(() => {
    loadInbox();
  }, [loadInbox]);

  // Polling thông minh (chống chồng request & tạm nghỉ khi ẩn tab): làm mới cột hội thoại mỗi 2 giây
  useEffect(() => {
    let cancelled = false;
    let timerId = null;

    const scheduleNext = (delay) => {
      if (cancelled) return;
      timerId = setTimeout(runPoll, delay);
    };

    const runPoll = async () => {
      if (cancelled) return;
      if (!document.hidden) {
        await loadInbox(true);
      }
      scheduleNext(2000);
    };

    const onVisibilityChange = () => {
      if (!document.hidden && !cancelled) {
        if (timerId) clearTimeout(timerId);
        runPoll();
      }
    };

    scheduleNext(2000);
    document.addEventListener("visibilitychange", onVisibilityChange);
    return () => {
      cancelled = true;
      if (timerId) clearTimeout(timerId);
      document.removeEventListener("visibilitychange", onVisibilityChange);
    };
  }, [loadInbox]);

  // Polling tin nhắn khung chat đang mở mỗi 1 giây (chờ xong mới hẹn tiếp, chống nghẽn VPS)
  useEffect(() => {
    if (!curConvoId) return;
    let cancelled = false;
    let timerId = null;

    const scheduleNext = (delay) => {
      if (cancelled) return;
      timerId = setTimeout(runMsgPoll, delay);
    };

    const runMsgPoll = async () => {
      if (cancelled) return;
      if (!document.hidden) {
        try {
          const msgRes = await getConversationMessages(curConvoId);
          if (cancelled) return;
          const msgs = msgRes.results || msgRes || [];
          setMessages((prev) => {
            const pendingOptimistic = prev.filter((item) => item._optimistic);
            const serverPrev = prev.filter((item) => !item._optimistic);
            const changed =
              msgs.length !== serverPrev.length ||
              (msgs.length > 0 &&
                serverPrev.length > 0 &&
                msgs[msgs.length - 1].id !== serverPrev[serverPrev.length - 1].id);
            if (!changed) return prev;
            if (msgs.length > 0) {
              markConvoAsRead(curConvoId, msgs[msgs.length - 1].id);
            }
            return pendingOptimistic.length > 0 ? [...msgs, ...pendingOptimistic] : msgs;
          });
        } catch {
          // bỏ qua lỗi mạng tạm thời
        }
      }
      scheduleNext(1000);
    };

    const onVisibilityChange = () => {
      if (!document.hidden && !cancelled) {
        if (timerId) clearTimeout(timerId);
        runMsgPoll();
      }
    };

    scheduleNext(1000);
    document.addEventListener("visibilitychange", onVisibilityChange);
    return () => {
      cancelled = true;
      if (timerId) clearTimeout(timerId);
      document.removeEventListener("visibilitychange", onVisibilityChange);
    };
  }, [curConvoId, markConvoAsRead]);

  // Polling phân tích AI tách riêng mỗi 3 giây (giảm tải CPU/DB cho VPS)
  useEffect(() => {
    const ticketId = curConvoData?.ticket;
    if (!curConvoId || !ticketId) return;
    let cancelled = false;
    let timerId = null;

    const scheduleNext = (delay) => {
      if (cancelled) return;
      timerId = setTimeout(runAiPoll, delay);
    };

    const runAiPoll = async () => {
      if (cancelled) return;
      if (!document.hidden) {
        try {
          const aiRes = await getAIAnalysisByTicket(ticketId);
          if (cancelled) return;
          const ais = aiRes.results || aiRes || [];
          if (ais.length > 0) {
            setAiAnalysis((prev) => (prev?.id === ais[0].id ? prev : ais[0]));
          }
        } catch {
          // bỏ qua
        }
      }
      scheduleNext(3000);
    };

    scheduleNext(3000);
    return () => {
      cancelled = true;
      if (timerId) clearTimeout(timerId);
    };
  }, [curConvoId, curConvoData?.ticket]);

  const selectConvo = useCallback(async (convoId) => {
    const convo = allConvosRef.current.find((c) => c.id === convoId);
    if (!convo) return;
    isFirstLoadRef.current = true;
    loadedConvoIdRef.current = convoId;
    setCurConvoId(convoId);
    setCurConvoData(convo);
    if (convo.lastMessageId) {
      markConvoAsRead(convo.id, convo.lastMessageId);
    }

    try {
      const [msgRes, aiRes] = await Promise.all([
        getConversationMessages(convoId).catch(() => []),
        convo.ticket ? getAIAnalysisByTicket(convo.ticket).catch(() => []) : [],
      ]);

      const msgs = msgRes.results || msgRes || [];
      const ais = aiRes.results || aiRes || [];
      setMessages(msgs);
      setAiAnalysis(ais.length > 0 ? ais[0] : null);
      if (msgs.length > 0) {
        markConvoAsRead(convoId, msgs[msgs.length - 1].id);
      }
    } catch (err) {
      console.error("Error fetching convo details:", err);
    }
  }, [markConvoAsRead]);

  useEffect(() => {
    if (curConvoId && allConvos.length > 0 && loadedConvoIdRef.current !== curConvoId) {
      selectConvo(curConvoId);
    }
  }, [curConvoId, allConvos.length, selectConvo]);

  useEffect(() => {
    if (!streamEndRef.current) return;
    if (isFirstLoadRef.current) {
      // Khi vừa chọn hoặc mở đoạn chat: nhảy ngay lập tức tới cuối tin nhắn, không chạy animation cuộn dài từ đầu tới cuối
      streamEndRef.current.scrollIntoView({ behavior: "auto" });
      isFirstLoadRef.current = false;
    } else {
      // Khi đang trò chuyện và có tin nhắn mới: cuộn mượt
      streamEndRef.current.scrollIntoView({ behavior: "smooth" });
    }
  }, [messages]);

  const filteredConvos = allConvos.filter((cv) => {
    // 1. Lọc nền tảng
    if (platformFilter !== "all") {
      const p = (cv.platform || "").toLowerCase();
      if (platformFilter === "tiktok" || platformFilter === "tiktok_shop") {
        if (!p.includes("tiktok")) return false;
      } else if (p !== platformFilter) {
        return false;
      }
    }

    // 2. Lọc trạng thái xử lý
    if (statusFilter !== "all") {
      const st = (cv.ticketStatus || "open").toLowerCase();
      if (statusFilter === "pending") {
        if (st !== "open" && st !== "in_progress") return false;
      } else if (statusFilter === "closed") {
        if (st !== "closed" && st !== "resolved") return false;
      } else if (st !== statusFilter) {
        return false;
      }
    }

    // 3. Lọc phân loại AI (Khiếu nại / Tư vấn)
    if (intentFilter !== "all") {
      const intentKey = normalizeIntentKey(cv.latestAiIntent) || (cv.ticketPriority === "critical" ? "complaint" : "consultation");
      if (intentKey !== intentFilter) return false;
    }

    // 3b. Lọc mức độ khẩn cấp (Khẩn cấp / Cao / Trung bình / Thấp)
    if (urgencyFilter !== "all") {
      const urgKey = (cv.latestAiUrgency || cv.ticketPriority || "medium").toLowerCase();
      if (urgKey !== urgencyFilter) return false;
    }

    // 4. Lọc cảm xúc AI (Tiêu cực / Trung tính / Tích cực)
    if (sentimentFilter !== "all") {
      const sentKey = normalizeSentimentKey(cv.latestAiSentiment);
      if (sentKey !== sentimentFilter) return false;
    }

    // 5. Tìm kiếm nhanh
    if (searchQuery) {
      const q = searchQuery.toLowerCase().trim();
      const matchName = cv.customerName.toLowerCase().includes(q);
      const matchPlatform = (cv.platform || "").toLowerCase().includes(q);
      const matchPhone = (cv.customerPhone || "").includes(q);
      const matchTitle = (cv.ticketTitle || "").toLowerCase().includes(q);
      const matchPreview = (cv.lastMessagePreview || "").toLowerCase().includes(q);
      if (!matchName && !matchPlatform && !matchPhone && !matchTitle && !matchPreview) return false;
    }
    return true;
  });

  const hasAnyActiveFilter =
    platformFilter !== "all" ||
    statusFilter !== "all" ||
    intentFilter !== "all" ||
    urgencyFilter !== "all" ||
    sentimentFilter !== "all" ||
    Boolean(searchQuery.trim());

  // Nếu đang bật bộ lọc mà hội thoại đang mở không nằm trong kết quả lọc -> tự chuyển sang hội thoại đầu tiên khớp lọc
  useEffect(() => {
    if (!hasAnyActiveFilter || filteredConvos.length === 0) return;
    const stillVisible = filteredConvos.some((cv) => cv.id === curConvoId);
    if (!stillVisible) {
      setCurConvoId(filteredConvos[0].id);
    }
  }, [hasAnyActiveFilter, filteredConvos, curConvoId]);

  const clearAllFilters = () => {
    setPlatformFilter("all");
    setStatusFilter("all");
    setIntentFilter("all");
    setUrgencyFilter("all");
    setSentimentFilter("all");
    setSearchQuery("");
    setSearchParams({});
  };

  const sendReply = async () => {
    const content = replyText.trim();
    if (!content || !curConvoId || isSending) return;

    const tempId = `opt_${Date.now()}`;
    const optimisticMsg = {
      id: tempId,
      direction: "outbound",
      sender_type: "agent",
      content,
      created_at: new Date().toISOString(),
      delivery_status: "sending",
      _optimistic: true,
    };

    // Optimistic UI: hiển thị bong bóng tin nhắn ngay lập tức 0ms như Messenger
    setIsSending(true);
    setReplyText("");
    setMessages((prev) => [...prev, optimisticMsg]);

    try {
      const savedMsg = await sendConversationMessage(curConvoId, { content });
      setMessages((prev) => {
        const replaced = prev.map((m) => (m.id === tempId ? savedMsg : m));
        // Nếu poll vừa kịp kéo tin thật về trước -> khử trùng ID
        const seen = new Set();
        return replaced.filter((m) => {
          if (seen.has(m.id)) return false;
          seen.add(m.id);
          return true;
        });
      });
      loadInbox(true);
    } catch (err) {
      console.error("Failed to send reply:", err);
      // Gỡ bong bóng tạm và khôi phục nội dung vào ô nhập để nhân viên không mất chữ
      setMessages((prev) => prev.filter((m) => m.id !== tempId));
      setReplyText(content);

      const rawErr = err?.data?.error || err?.data?.detail || "";
      const low = String(rawErr).toLowerCase();
      if (low.includes("outside of allowed window") || low.includes("24 hour") || low.includes("2018278")) {
        alert(
          "Không thể gửi tin: Hội thoại Facebook/Instagram đã quá khung 24 giờ kể từ tin nhắn cuối của khách.\n\nVui lòng để khách nhắn lại 1 tin mới trước rồi trả lời nhé!"
        );
      } else if (low.includes("session has expired") || low.includes("expired") || low.includes("oauth") || low.includes("invalid token")) {
        alert(`Token kết nối của kênh này đã hết hạn, cần cấp lại token mới.\n\nChi tiết: ${rawErr}`);
      } else if (rawErr) {
        alert(`Gửi tin nhắn thất bại:\n${rawErr}`);
      } else {
        alert("Gửi tin nhắn thất bại, vui lòng kiểm tra kết nối.");
      }
    } finally {
      setIsSending(false);
    }
  };

  const toggleTicketStatus = async (ticketId) => {
    if (!ticketId || !curConvoData) return;
    const currentStatus = curConvoData.ticketStatus || curConvoData.ticketObj?.status || "open";
    const nextStatus =
      currentStatus === "open"
        ? "in_progress"
        : currentStatus === "in_progress"
        ? "closed"
        : currentStatus === "resolved"
        ? "closed"
        : "open";

    try {
      await updateTicket(ticketId, { status: nextStatus });

      // Cập nhật tức thì state giao diện (cả danh sách bên trái và hội thoại đang mở)
      setAllConvos((prev) =>
        prev.map((cv) =>
          cv.ticket === ticketId
            ? {
                ...cv,
                ticketStatus: nextStatus,
                ticketObj: { ...(cv.ticketObj || {}), status: nextStatus },
              }
            : cv
        )
      );
      setCurConvoData((prev) =>
        prev && prev.ticket === ticketId
          ? {
              ...prev,
              ticketStatus: nextStatus,
              ticketObj: { ...(prev.ticketObj || {}), status: nextStatus },
            }
          : prev
      );

      loadInbox(true);
    } catch (err) {
      console.error("Failed to toggle ticket status:", err);
      alert("Không thể đổi trạng thái ticket, vui lòng thử lại.");
    }
  };

  const aiRepliesList = Array.isArray(aiAnalysis?.raw_result?.suggested_replies)
    ? aiAnalysis.raw_result.suggested_replies.filter((s) => typeof s === "string" && s.trim())
    : [];

  const suggestions =
    aiRepliesList.length > 0
      ? aiRepliesList
      : [
          ...(aiAnalysis?.suggested_reply ? [aiAnalysis.suggested_reply] : []),
          "Dạ Migcool chào bạn! Mình có thể hỗ trợ gì cho đơn hàng của bạn ạ?",
          "Dạ bên mình đã kiểm tra và gửi yêu cầu xử lý ngay cho bạn rồi ạ.",
          "Bạn vui lòng cung cấp thêm mã đơn hàng để bên mình tra cứu nhanh nhé!",
        ];

  const pInfo = curConvoData ? getPlatformInfo(curConvoData.platform) : null;
  const cust = curConvoData?.customerObj || {};
  const t = curConvoData?.ticketObj || {};

  const isConvoUnread = (cv) => {
    if (!cv || !cv.lastMessageId) return false;
    if (cv.id === curConvoId) return false;
    if (cv.lastMessageDirection !== "inbound") return false;
    const seenId = readMap[cv.id] || 0;
    return cv.lastMessageId > seenId;
  };

  const unreadCount = allConvos.filter(isConvoUnread).length;

  return (
    <div className="inbox-workspace">
      {/* ═══════════════════════════════════════════════════════
          CỘT 1: DANH SÁCH HỘI THOẠI (FEED) - 310px
          ═══════════════════════════════════════════════════════ */}
      <aside className="inbox-col-feed">
        {/* Header Search & Counter */}
        <div className="inbox-feed-header">
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: "10px" }}>
            <div style={{ display: "flex", alignItems: "center", gap: "8px" }}>
              <span style={{ fontSize: ".88rem", fontWeight: 700, color: "var(--text)" }}>Hội thoại</span>
              <span className="nav-badge">{allConvos.length}</span>
              {unreadCount > 0 && (
                <span
                  style={{
                    fontSize: ".66rem",
                    fontWeight: 700,
                    padding: "2px 7px",
                    borderRadius: "999px",
                    background: "#3B82F6",
                    color: "#FFFFFF",
                  }}
                >
                  {unreadCount} mới
                </span>
              )}
            </div>
            <button
              className="btn btn-ghost btn-sm"
              onClick={() => loadInbox(true)}
              title="Tải lại danh sách"
              style={{ padding: "4px 8px" }}
            >
              <i className="fa-solid fa-arrows-rotate" />
            </button>
          </div>

          {/* Quick Search */}
          <div style={{ position: "relative" }}>
            <i
              className="fa-solid fa-magnifying-glass"
              style={{
                position: "absolute",
                left: "10px",
                top: "50%",
                transform: "translateY(-50%)",
                color: "var(--text-dim)",
                fontSize: ".75rem",
              }}
            />
            <input
              type="text"
              placeholder="Tìm khách, kênh, SĐT..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              style={{
                width: "100%",
                background: "var(--bg-card)",
                border: "1px solid var(--border)",
                borderRadius: "var(--radius-sm)",
                padding: "7px 10px 7px 30px",
                fontSize: ".78rem",
                color: "var(--text)",
                outline: "none",
              }}
            />
          </div>
        </div>

        {/* Bộ lọc tinh gọn: Phân loại AI + 2 Dropdown (Nền tảng & Trạng thái) + Chip cảm xúc */}
        <div
          style={{
            padding: "8px 12px",
            borderBottom: "1px solid var(--border)",
            background: "var(--bg-panel)",
            display: "flex",
            flexDirection: "column",
            gap: "8px",
            flexShrink: 0,
          }}
        >
          {/* Hàng 1: 2 Dropdown Phân loại AI (Khiếu nại/Tư vấn) & Mức độ khẩn cấp */}
          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "6px" }}>
            <IconDropdown
              ariaLabel="Lọc theo phân loại AI"
              value={intentFilter}
              onChange={setIntentFilter}
              options={[
                { value: "all", label: "Phân loại", icon: "fa-solid fa-tags", color: "#94A3B8" },
                { value: "complaint", label: "Khiếu nại", icon: "fa-solid fa-triangle-exclamation", color: "#EF4444" },
                { value: "consultation", label: "Tư vấn", icon: "fa-solid fa-headset", color: "#38BDF8" },
              ]}
            />

            <IconDropdown
              ariaLabel="Lọc theo mức độ khẩn cấp"
              value={urgencyFilter}
              onChange={setUrgencyFilter}
              options={[
                { value: "all", label: "Mức độ", icon: "fa-solid fa-gauge-high", color: "#94A3B8" },
                { value: "critical", label: "Khẩn cấp", icon: "fa-solid fa-fire", color: "#EF4444" },
                { value: "high", label: "Cao", icon: "fa-solid fa-arrow-up", color: "#F97316" },
                { value: "medium", label: "Trung bình", icon: "fa-solid fa-minus", color: "#3B82F6" },
                { value: "low", label: "Thấp", icon: "fa-solid fa-arrow-down", color: "#10B981" },
              ]}
            />
          </div>

          {/* Hàng 2: 2 Dropdown có Icon thương hiệu & chấm màu trạng thái */}
          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "6px" }}>
            <IconDropdown
              ariaLabel="Lọc theo nền tảng"
              value={platformFilter}
              onChange={setPlatformFilter}
              options={[
                { value: "all", label: "Tất cả kênh", icon: "fa-solid fa-layer-group", color: "#94A3B8" },
                { value: "telegram", label: "Telegram", icon: "fa-brands fa-telegram", color: "#38BDF8" },
                { value: "facebook", label: "Facebook", icon: "fa-brands fa-facebook", color: "#3B82F6" },
                { value: "instagram", label: "Instagram", icon: "fa-brands fa-instagram", color: "#EC4899" },
                { value: "shopee", label: "Shopee", icon: "fa-solid fa-bag-shopping", color: "#F97316" },
              ]}
            />

            <IconDropdown
              ariaLabel="Lọc theo trạng thái xử lý"
              value={statusFilter}
              onChange={setStatusFilter}
              options={[
                { value: "all", label: "Trạng thái", icon: "fa-solid fa-list-check", color: "#94A3B8" },
                { value: "open", label: "Chưa xử lý", dot: "#F59E0B" },
                { value: "in_progress", label: "Đang xử lý", dot: "#3B82F6" },
                { value: "closed", label: "Đã xử lý", dot: "#10B981" },
                { value: "pending", label: "Cần xử lý", icon: "fa-solid fa-clock", color: "#F59E0B" },
              ]}
            />
          </div>

          {/* Chip lọc cảm xúc (khi lọc từ Dashboard hoặc bấm chọn) + Nút xóa lọc */}
          {(sentimentFilter !== "all" || hasAnyActiveFilter) && (
            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: "6px", flexWrap: "wrap" }}>
              {sentimentFilter !== "all" ? (
                <span
                  className={`pill ${
                    sentimentFilter === "negative"
                      ? "pill-neg"
                      : sentimentFilter === "positive"
                      ? "pill-closed"
                      : "pill-neu"
                  }`}
                  style={{ display: "inline-flex", alignItems: "center", gap: "6px", fontSize: ".68rem", padding: "2px 8px" }}
                >
                  <span>
                    {sentimentFilter === "negative"
                      ? "😡 Cảm xúc: Tiêu cực"
                      : sentimentFilter === "positive"
                      ? "😊 Cảm xúc: Tích cực"
                      : "😐 Cảm xúc: Trung tính"}
                  </span>
                  <button
                    type="button"
                    onClick={() => {
                      setSentimentFilter("all");
                      const next = new URLSearchParams(searchParams);
                      next.delete("sentiment");
                      setSearchParams(next);
                    }}
                    style={{ background: "none", border: "none", color: "inherit", cursor: "pointer", padding: 0, fontWeight: 700 }}
                    title="Bỏ lọc cảm xúc"
                  >
                    ×
                  </button>
                </span>
              ) : (
                <span style={{ fontSize: ".68rem", color: "var(--text-dim)" }}>
                  Hiển thị {filteredConvos.length}/{allConvos.length} hội thoại
                </span>
              )}

              {hasAnyActiveFilter && (
                <button
                  type="button"
                  onClick={clearAllFilters}
                  style={{
                    background: "none",
                    border: "none",
                    color: "var(--accent-text)",
                    fontSize: ".68rem",
                    cursor: "pointer",
                    padding: "2px 4px",
                    fontWeight: 600,
                  }}
                >
                  Xóa lọc
                </button>
              )}
            </div>
          )}
        </div>

        {/* Conversation Items List */}
        <div className="inbox-feed-list">
          {isLoading ? (
            <div style={{ padding: "50px 16px", textAlign: "center", color: "var(--text-dim)" }}>
              <div className="spin" />
              <p style={{ marginTop: "10px", fontSize: ".76rem" }}>Đang tải hội thoại...</p>
            </div>
          ) : filteredConvos.length === 0 ? (
            <div style={{ padding: "40px 16px", textAlign: "center", color: "var(--text-dim)", fontSize: ".78rem" }}>
              Không tìm thấy hội thoại phù hợp
            </div>
          ) : (
            filteredConvos.map((cv) => {
              const platform = getPlatformInfo(cv.platform);
              const isActive = cv.id === curConvoId;
              const unread = isConvoUnread(cv);
              const isPopping = Boolean(poppingIds[cv.id]);
              return (
                <div
                  key={cv.id}
                  className={`c-item ${isActive ? "active" : ""} ${unread ? "unread" : ""} ${isPopping ? "pop-up" : ""}`}
                  onClick={() => selectConvo(cv.id)}
                >
                  <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: "6px" }}>
                    <div className="c-name" style={{ minWidth: 0, flex: 1 }}>
                      <i className={platform.icon} style={{ color: platform.color, fontSize: ".82rem", flexShrink: 0 }} />
                      <span style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                        {cv.customerName}
                      </span>
                    </div>
                    <div style={{ display: "flex", alignItems: "center", gap: "6px", flexShrink: 0 }}>
                      <span
                        style={{
                          fontSize: ".66rem",
                          color: unread ? "#60A5FA" : "var(--text-dim)",
                          fontWeight: unread ? 700 : 400,
                        }}
                      >
                        {(() => {
                          const rawTs = cv.last_message_at || cv.created_at;
                          if (!rawTs) return `#${cv.id}`;
                          const d = new Date(rawTs);
                          const now = new Date();
                          const sameDay =
                            d.getDate() === now.getDate() &&
                            d.getMonth() === now.getMonth() &&
                            d.getFullYear() === now.getFullYear();
                          return sameDay
                            ? d.toLocaleTimeString("vi-VN", { hour: "2-digit", minute: "2-digit" })
                            : d.toLocaleDateString("vi-VN", { day: "2-digit", month: "2-digit" });
                        })()}
                      </span>
                      {unread && <span className="unread-dot" title="Tin nhắn mới chưa đọc" />}
                    </div>
                  </div>
                  <div className="c-preview" title={cv.lastMessagePreview}>
                    {cv.lastMessagePreview}
                  </div>
                  <div className="c-meta" style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "6px" }}>
                    <span style={{ fontSize: ".66rem", color: unread ? "#93C5FD" : "var(--text-dim)" }}>
                      {platform.name} · #{cv.ticket}
                    </span>
                    <div style={{ display: "flex", alignItems: "center", gap: "4px" }}>
                      {(() => {
                        const urgKey = (cv.latestAiUrgency || cv.ticketPriority || "medium").toLowerCase();
                        const isPending = cv.ticketStatus !== "closed" && cv.ticketStatus !== "resolved";
                        if (isPending && (urgKey === "critical" || urgKey === "high")) {
                          const urg = getUrgencyBadge(urgKey);
                          return (
                            <span
                              title={`Mức độ ưu tiên: ${urg.label}`}
                              style={{
                                display: "inline-flex",
                                alignItems: "center",
                                gap: "3px",
                                fontSize: ".6rem",
                                padding: "2px 6px",
                                borderRadius: "999px",
                                fontWeight: 700,
                                background: urg.bg,
                                color: urg.color,
                                border: `1px solid ${urg.border}`,
                              }}
                            >
                              <i className={urg.icon} style={{ fontSize: ".56rem" }} />
                              {urg.label}
                            </span>
                          );
                        }
                        return null;
                      })()}
                      {(() => {
                        const st = getTicketStatusBadge(cv.ticketStatus);
                        return (
                          <span
                            className={`pill ${st.className}`}
                            style={{ fontSize: ".62rem", padding: "2px 7px", fontWeight: 600 }}
                          >
                            {st.label}
                          </span>
                        );
                      })()}
                    </div>
                  </div>
                </div>
              );
            })
          )}
        </div>
      </aside>

      {/* ═══════════════════════════════════════════════════════
          CỘT 2: KHUNG CHAT CHÍNH (OMNICHANNEL CHAT CANVAS) - FLEX 1
          ═══════════════════════════════════════════════════════ */}
      <main className="inbox-col-chat">
        {!curConvoData ? (
          <div style={{ flex: 1, display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", color: "var(--text-dim)", gap: "12px", padding: "40px" }}>
            <div style={{ width: "56px", height: "56px", borderRadius: "var(--radius)", background: "var(--bg-card)", border: "1px solid var(--border)", display: "flex", alignItems: "center", justifyContent: "center", color: "var(--text-muted)", fontSize: "1.4rem" }}>
              <i className="fa-solid fa-inbox" />
            </div>
            <div style={{ fontSize: ".95rem", fontWeight: 600, color: "var(--text)" }}>Chọn một hội thoại để xử lý</div>
            <p style={{ fontSize: ".78rem", color: "var(--text-dim)", maxWidth: "340px", textAlign: "center", lineHeight: 1.5 }}>
              Hệ thống tự động gom tin nhắn từ Facebook, Instagram, Shopee và Telegram kèm gợi ý trả lời từ Trợ lý AI.
            </p>
          </div>
        ) : (
          <>
            {/* Chat Header */}
            <div className="inbox-chat-header">
              <div style={{ display: "flex", alignItems: "center", gap: "12px", minWidth: 0 }}>
                <div style={{ width: "38px", height: "38px", borderRadius: "var(--radius-sm)", background: "var(--bg-card)", border: "1px solid var(--border)", display: "flex", alignItems: "center", justifyContent: "center", fontWeight: 700, color: "var(--accent-text)", fontSize: ".9rem", flexShrink: 0 }}>
                  {curConvoData.customerName.charAt(0)}
                </div>
                <div style={{ minWidth: 0 }}>
                  <div style={{ fontSize: ".88rem", fontWeight: 600, color: "var(--text)", display: "flex", alignItems: "center", gap: "8px" }}>
                    <span style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                      {curConvoData.customerName}
                    </span>
                    <span style={{ fontSize: ".68rem", padding: "2px 7px", borderRadius: "4px", background: "rgba(255,255,255,0.06)", color: "var(--text-muted)", display: "inline-flex", alignItems: "center", gap: "4px", flexShrink: 0 }}>
                      <i className={pInfo?.icon} style={{ color: pInfo?.color }} /> {pInfo?.name}
                    </span>
                  </div>
                  <div
                    title={`Ticket #${curConvoData.ticket} · ${curConvoData.ticketTitle}`}
                    style={{
                      fontSize: ".72rem",
                      color: "var(--text-dim)",
                      marginTop: "2px",
                      overflow: "hidden",
                      textOverflow: "ellipsis",
                      whiteSpace: "nowrap",
                    }}
                  >
                    Ticket #{curConvoData.ticket} · {curConvoData.ticketTitle} {cust.phone ? `· SĐT: ${cust.phone}` : ""}
                  </div>
                </div>
              </div>

              {/* Status, Classification, Sentiment & Actions */}
              {(() => {
                const rawAi = aiAnalysis?.raw_result && typeof aiAnalysis.raw_result === "object" ? aiAnalysis.raw_result : {};
                const subIntent = rawAi.sub_intent || "";
                const trend = rawAi.sentiment_trend || "stable";
                const trendText =
                  trend === "recovered"
                    ? "↗ Đã dịu lại"
                    : trend === "de-escalating"
                    ? "↘ Hạ nhiệt"
                    : trend === "escalating"
                    ? "↗ Căng thẳng"
                    : "";
                const curStatusBadge = getTicketStatusBadge(curConvoData.ticketStatus);
                return (
                  <div style={{ display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap", justifyContent: "flex-end" }}>
                    {/* 1. Phân loại tin nhắn */}
                    {aiAnalysis?.predicted_intent === "Khiếu nại" ? (
                      <span
                        title={subIntent || "Khiếu nại"}
                        style={{ fontSize: ".74rem", padding: "4px 10px", borderRadius: "6px", background: "rgba(239, 68, 68, 0.18)", color: "#EF4444", fontWeight: 700, display: "inline-flex", alignItems: "center", gap: "5px", border: "1px solid rgba(239, 68, 68, 0.3)" }}
                      >
                        <i className="fa-solid fa-triangle-exclamation" /> Khiếu nại
                      </span>
                    ) : (
                      <span
                        title={subIntent || "Tư vấn"}
                        style={{ fontSize: ".74rem", padding: "4px 10px", borderRadius: "6px", background: "rgba(59, 130, 246, 0.18)", color: "#38BDF8", fontWeight: 700, display: "inline-flex", alignItems: "center", gap: "5px", border: "1px solid rgba(59, 130, 246, 0.3)" }}
                      >
                        <i className="fa-solid fa-headset" /> {subIntent === "Tra cứu đơn hàng" ? "Tư vấn · Tra cứu đơn" : "Tư vấn"}
                      </span>
                    )}

                    {/* 2. Chỉ số cảm xúc theo ngữ cảnh phiên + xu hướng */}
                    {aiAnalysis?.sentiment === "Tiêu cực" || aiAnalysis?.sentiment === "negative" ? (
                      <span
                        title={rawAi.reason || "Cảm xúc tiêu cực theo phiên hội thoại"}
                        className="pill pill-neg"
                        style={{ display: "inline-flex", alignItems: "center", gap: "5px", fontSize: ".74rem", padding: "4px 10px", fontWeight: 600 }}
                      >
                        😡 Tiêu cực{trendText ? <span style={{ opacity: 0.85, fontSize: ".68rem" }}>({trendText})</span> : null}
                      </span>
                    ) : aiAnalysis?.sentiment === "Tích cực" || aiAnalysis?.sentiment === "positive" ? (
                      <span
                        title={rawAi.reason || "Cảm xúc tích cực theo phiên hội thoại"}
                        className="pill pill-closed"
                        style={{ display: "inline-flex", alignItems: "center", gap: "5px", fontSize: ".74rem", padding: "4px 10px", fontWeight: 600 }}
                      >
                        😊 Tích cực{trendText ? <span style={{ opacity: 0.85, fontSize: ".68rem" }}>({trendText})</span> : null}
                      </span>
                    ) : (
                      <span
                        title={rawAi.reason || "Cảm xúc trung tính theo phiên hội thoại"}
                        className="pill pill-neu"
                        style={{ display: "inline-flex", alignItems: "center", gap: "5px", fontSize: ".74rem", padding: "4px 10px", fontWeight: 600 }}
                      >
                        😐 Trung tính{trendText ? <span style={{ opacity: 0.85, fontSize: ".68rem" }}>({trendText})</span> : null}
                      </span>
                    )}

                    {/* 2b. Mức độ khẩn cấp (Urgency) */}
                    {(() => {
                      const urg = getUrgencyBadge(aiAnalysis?.urgency || curConvoData.latestAiUrgency || curConvoData.ticketPriority);
                      return (
                        <span
                          title={`Mức độ khẩn cấp do AI đánh giá: ${urg.label}`}
                          style={{
                            display: "inline-flex",
                            alignItems: "center",
                            gap: "5px",
                            fontSize: ".72rem",
                            padding: "4px 9px",
                            borderRadius: "999px",
                            fontWeight: 700,
                            background: urg.bg,
                            color: urg.color,
                            border: `1px solid ${urg.border}`,
                          }}
                        >
                          <i className={urg.icon} style={{ fontSize: ".66rem" }} />
                          {urg.label}
                        </span>
                      );
                    })()}

                    {/* 3. Đổi trạng thái Ticket */}
                    <button
                      className="btn btn-secondary btn-sm"
                      onClick={() => toggleTicketStatus(curConvoData.ticket)}
                      title={`Trạng thái hiện tại: ${curStatusBadge.label} (Nhấn để chuyển trạng thái tiếp theo)`}
                      style={{ display: "inline-flex", alignItems: "center", gap: "6px", padding: "5px 12px", fontSize: ".76rem" }}
                    >
                      <i className="fa-solid fa-rotate" /> Đổi trạng thái
                    </button>
                  </div>
                );
              })()}
            </div>

            {/* AI Context Insight Strip (1 dòng giải thích ngữ cảnh toàn phiên) */}
            {aiAnalysis?.raw_result?.reason && (
              <div
                style={{
                  padding: "6px 18px",
                  background: "rgba(99, 102, 241, 0.08)",
                  borderBottom: "1px solid var(--border-subtle)",
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "space-between",
                  gap: "12px",
                  fontSize: ".73rem",
                  color: "var(--text-muted)",
                }}
              >
                <div style={{ display: "flex", alignItems: "center", gap: "8px", minWidth: 0 }}>
                  <i className="fa-solid fa-brain" style={{ color: "var(--accent-text)", flexShrink: 0 }} />
                  <span style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                    <strong style={{ color: "var(--text)", fontWeight: 600 }}>Nhận định phiên:</strong>{" "}
                    {aiAnalysis.raw_result.reason}
                  </span>
                </div>
                <span
                  style={{
                    fontSize: ".66rem",
                    color: "var(--text-dim)",
                    flexShrink: 0,
                    padding: "2px 7px",
                    borderRadius: "4px",
                    background: "rgba(255,255,255,0.04)",
                    border: "1px solid var(--border-subtle)",
                  }}
                >
                  {aiAnalysis.raw_result.analysis_mode === "llm-context"
                    ? `LLM · ${aiAnalysis.model_name}`
                    : `Ngữ cảnh phiên · Điểm ${aiAnalysis.raw_result.sentiment_score ?? 0}`}
                </span>
              </div>
            )}

            {/* Messages Stream */}
            <div className="msg-stream">
              {messages.length === 0 ? (
                <div style={{ textAlign: "center", padding: "40px", color: "var(--text-dim)", fontSize: ".78rem" }}>
                  Chưa có tin nhắn nào trong hội thoại này
                </div>
              ) : (
                messages.map((m) => {
                  const isOut = m.direction === "outbound";
                  const timeStr = m.created_at
                    ? new Date(m.created_at).toLocaleTimeString("vi-VN", { hour: "2-digit", minute: "2-digit" })
                    : "";
                  return (
                    <div key={m.id} className={`msg-row ${isOut ? "outbound" : "inbound"}`}>
                      <div style={{ display: "flex", flexDirection: "column", alignItems: isOut ? "flex-end" : "flex-start", maxWidth: "100%" }}>
                        <div className="msg-bubble" style={m._optimistic ? { opacity: 0.78 } : undefined}>
                          {renderBubbleContent(m.content)}
                        </div>
                        <div className="msg-meta">
                          <span>{m._optimistic ? "Đang gửi..." : timeStr}</span>
                          {isOut && !m._optimistic && (
                            <i className="fa-solid fa-check-double" style={{ fontSize: ".65rem", color: "var(--accent-text)" }} />
                          )}
                        </div>
                      </div>
                    </div>
                  );
                })
              )}
              <div ref={streamEndRef} />
            </div>

            {/* AI Smart Suggestions Bar */}
            <div className="inbox-ai-bar">
              <span style={{ fontSize: ".68rem", fontWeight: 700, color: "var(--accent-text)", display: "flex", alignItems: "center", gap: "4px", flexShrink: 0 }}>
                <i className="fa-solid fa-wand-magic-sparkles" /> Gợi ý AI:
              </span>
              <div style={{ display: "flex", gap: "8px", overflowX: "auto", minWidth: 0, flex: 1 }}>
                {suggestions.map((s, idx) => (
                  <button
                    key={idx}
                    className="ai-chip"
                    onClick={() => setReplyText(s)}
                    title={`${s}\n\n(Nhấn để chèn vào ô nhập tin)`}
                  >
                    <span style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                      {s}
                    </span>
                  </button>
                ))}
              </div>
            </div>

            {/* Message Composer */}
            <div className="inbox-composer-box">
              <div style={{ border: "1px solid var(--border)", borderRadius: "var(--radius-sm)", background: "var(--bg-card)", overflow: "hidden" }}>
                <textarea
                  placeholder="Nhập tin nhắn phản hồi khách hàng (Enter để gửi, Shift+Enter xuống dòng)..."
                  rows="3"
                  value={replyText}
                  onChange={(e) => setReplyText(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" && !e.shiftKey) {
                      e.preventDefault();
                      sendReply();
                    }
                  }}
                  style={{
                    width: "100%",
                    border: "none",
                    background: "transparent",
                    padding: "10px 14px",
                    color: "var(--text)",
                    fontFamily: "inherit",
                    fontSize: ".82rem",
                    resize: "none",
                    outline: "none",
                  }}
                />
                <div style={{ padding: "8px 12px", background: "var(--bg-input)", borderTop: "1px solid var(--border-subtle)", display: "flex", alignItems: "center", justifyContent: "space-between" }}>
                  <div style={{ fontSize: ".7rem", color: "var(--text-dim)", display: "flex", alignItems: "center", gap: "6px" }}>
                    <i className={pInfo?.icon} style={{ color: pInfo?.color }} />
                    <span>Đang trả lời trực tiếp qua {pInfo?.name}</span>
                  </div>
                  <button className="btn btn-primary btn-sm" onClick={sendReply} disabled={isSending || !replyText.trim()}>
                    <i className="fa-solid fa-paper-plane" /> {isSending ? "Đang gửi..." : "Gửi tin"}
                  </button>
                </div>
              </div>
            </div>
          </>
        )}
      </main>
    </div>
  );
}

export default ConversationsPage;
