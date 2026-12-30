"use client";

/**
 * Bell dropdown panel polling backend notifications for drift, rebalance, regime, and risk alerts.
 * Supports marking individual or all items read, dismissing alerts, and deep-linking to dashboard tabs.
 */
import React, { useState, useEffect, useRef } from "react";
import {
  AppNotification,
  fetchNotifications,
  fetchUnreadNotificationCount,
  markNotificationRead,
  markAllNotificationsRead,
  dismissNotification,
} from "../lib/api";
import { NavigationTab } from "../lib/brand";
import {
  IconBell,
  IconX,
  IconAlertTriangle,
  IconRefresh,
  IconShield,
  IconArrowUpRight,
  IconBolt,
  IconInfo,
} from "./icons";

interface NotificationsPanelProps {
  onNavigateTab?: (tab: NavigationTab) => void;
}

/** Renders the notification bell trigger and polling alert popover with read/dismiss controls. */
export function NotificationsPanel({ onNavigateTab }: NotificationsPanelProps) {
  const [isOpen, setIsOpen] = useState(false);
  const [notifications, setNotifications] = useState<AppNotification[]>([]);
  const [unreadCount, setUnreadCount] = useState<number>(0);
  const [loading, setLoading] = useState(false);
  const [nowMs, setNowMs] = useState<number>(0);
  const panelRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    let active = true;
    // Polls the backend for unread notifications and updates panel state.
    const poll = async () => {
      try {
        const [count, notifs] = await Promise.all([
          fetchUnreadNotificationCount(),
          fetchNotifications(false),
        ]);
        if (!active) return;
        setUnreadCount(count);
        setNotifications(notifs);
        setNowMs(Date.now());
      } catch {
        // Quiet fail in background polling
      }
    };

    const initTimer = setTimeout(() => {
      void poll();
    }, 0);
    const interval = setInterval(() => {
      void poll();
    }, 30000);
    return () => {
      active = false;
      clearTimeout(initTimer);
      clearInterval(interval);
    };
  }, []);

  // Close on outside click
  useEffect(() => {
    // Closes the notifications dropdown when the user clicks outside it.
    function handleClickOutside(e: MouseEvent) {
      if (panelRef.current && !panelRef.current.contains(e.target as Node)) {
        setIsOpen(false);
      }
    }
    if (isOpen) {
      document.addEventListener("mousedown", handleClickOutside);
    }
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, [isOpen]);

  /** Marks a single notification read on the server and decrements the local unread counter. */
  const handleMarkRead = async (notifId: string) => {
    try {
      await markNotificationRead(notifId);
      setNotifications((prev) =>
        prev.map((n) => (n.notification_id === notifId ? { ...n, read_at: new Date().toISOString() } : n))
      );
      setUnreadCount((prev) => Math.max(0, prev - 1));
    } catch (err) {
      console.error("Failed to mark notification read:", err);
    }
  };

  /** Marks every notification read via the API and zeroes the local unread badge. */
  const handleMarkAllRead = async () => {
    setLoading(true);
    try {
      await markAllNotificationsRead();
      const nowStr = new Date().toISOString();
      setNotifications((prev) => prev.map((n) => ({ ...n, read_at: n.read_at || nowStr })));
      setUnreadCount(0);
    } catch (err) {
      console.error("Failed to mark all notifications read:", err);
    } finally {
      setLoading(false);
    }
  };

  /** Dismisses a notification via DELETE and updates the local list and unread counter. */
  const handleDismiss = async (e: React.MouseEvent, notifId: string) => {
    e.stopPropagation();
    try {
      await dismissNotification(notifId);
      const target = notifications.find((n) => n.notification_id === notifId);
      if (target && !target.read_at) {
        setUnreadCount((prev) => Math.max(0, prev - 1));
      }
      setNotifications((prev) => prev.filter((n) => n.notification_id !== notifId));
    } catch (err) {
      console.error("Failed to dismiss notification:", err);
    }
  };

  /** Marks the clicked notification read and routes the user to its corresponding dashboard tab. */
  const handleNotificationClick = (notif: AppNotification) => {
    if (!notif.read_at) {
      handleMarkRead(notif.notification_id);
    }
    if (onNavigateTab) {
      const type = notif.notification_type;
      if (type.includes("drift") || type.includes("rebalance")) {
        onNavigateTab("diagnosis");
      } else if (type.includes("agent") || type.includes("regime")) {
        onNavigateTab("scenarios");
      } else {
        onNavigateTab("results");
      }
      setIsOpen(false);
    }
  };

  /** Formats an ISO timestamp as a compact relative duration (e.g., "Just now", "12m ago", "3d ago"). */
  const formatTimeAgo = (isoString: string) => {
    if (!isoString || !nowMs) return "";
    try {
      const diffMs = nowMs - new Date(isoString).getTime();
      const diffMins = Math.floor(diffMs / 60000);
      if (diffMins < 1) return "Just now";
      if (diffMins < 60) return `${diffMins}m ago`;
      const diffHours = Math.floor(diffMins / 60);
      if (diffHours < 24) return `${diffHours}h ago`;
      const diffDays = Math.floor(diffHours / 24);
      return `${diffDays}d ago`;
    } catch {
      return "";
    }
  };

  /** Selects an appropriate status icon based on notification type (drift, risk, agent, or info). */
  const getNotifIcon = (type: string) => {
    if (type.includes("drift") || type.includes("rebalance")) {
      return <IconRefresh className="w-4 h-4 text-[#D97706]" />;
    }
    if (type.includes("concentration") || type.includes("risk")) {
      return <IconAlertTriangle className="w-4 h-4 text-[#DC2626]" />;
    }
    if (type.includes("agent") || type.includes("regime")) {
      return <IconBolt className="w-4 h-4 text-[#285C4D]" />;
    }
    return <IconInfo className="w-4 h-4 text-[#142A3B]" />;
  };

  return (
    <div className="relative" ref={panelRef}>
      {/* Bell Trigger Button */}
      <button
        onClick={() => {
          const nextOpen = !isOpen;
          setIsOpen(nextOpen);
          if (nextOpen) {
            Promise.all([fetchUnreadNotificationCount(), fetchNotifications(false)])
              .then(([count, notifs]) => {
                setUnreadCount(count);
                setNotifications(notifs);
                setNowMs(Date.now());
              })
              .catch(() => {});
          }
        }}
        type="button"
        aria-label="Open notifications"
        className="relative w-9 h-9 rounded-xl bg-[#F7F6F1] border border-[#E3E0D6] hover:border-[#D6D3C8] text-[#4A5568] flex items-center justify-center transition-colors cursor-pointer"
        title="Notifications & Portfolio Alerts"
      >
        <IconBell className="w-4.5 h-4.5 text-[#142A3B]" />
        {unreadCount > 0 && (
          <span className="absolute -top-1 -right-1 px-1.5 py-0.2 text-[10px] font-bold bg-[#DC2626] text-white rounded-full ring-2 ring-white">
            {unreadCount > 9 ? "9+" : unreadCount}
          </span>
        )}
      </button>

      {/* Dropdown Panel */}
      {isOpen && (
        <div className="absolute right-0 mt-2 w-80 sm:w-96 bg-white rounded-2xl shadow-xl border border-[#E3E0D6] overflow-hidden z-50 animate-fadeIn">
          {/* Header */}
          <div className="px-4 py-3 bg-[#F7F6F1] border-b border-[#E3E0D6] flex items-center justify-between">
            <div className="flex items-center gap-2">
              <span className="font-bold text-xs uppercase tracking-wider text-[#142A3B]">
                Portfolio Alerts & Events
              </span>
              {unreadCount > 0 && (
                <span className="px-2 py-0.5 text-[10px] font-extrabold bg-[#285C4D] text-white rounded-full">
                  {unreadCount} new
                </span>
              )}
            </div>

            {unreadCount > 0 && (
              <button
                type="button"
                onClick={handleMarkAllRead}
                disabled={loading}
                className="text-[11px] font-semibold text-[#285C4D] hover:underline cursor-pointer"
              >
                Mark all read
              </button>
            )}
          </div>

          {/* List */}
          <div className="max-h-96 overflow-y-auto divide-y divide-[#EFECE4]">
            {notifications.length === 0 ? (
              <div className="py-10 px-4 text-center">
                <div className="w-10 h-10 rounded-full bg-[#ECF3F0] text-[#285C4D] mx-auto flex items-center justify-center mb-2">
                  <IconShield className="w-5 h-5" />
                </div>
                <p className="text-xs font-bold text-[#142A3B]">No New Alerts</p>
                <p className="text-[11px] text-[#526277] mt-1">
                  Your portfolio holdings are operating within policy parameters.
                </p>
              </div>
            ) : (
              notifications.map((n) => {
                const isUnread = !n.read_at;
                return (
                  <div
                    key={n.notification_id}
                    onClick={() => handleNotificationClick(n)}
                    className={`p-3.5 transition-colors cursor-pointer flex gap-3 group relative ${
                      isUnread ? "bg-[#FFFBF5] hover:bg-[#FEF3C7]/40" : "hover:bg-[#F7F6F1]"
                    }`}
                  >
                    <div className="mt-0.5 flex-shrink-0">{getNotifIcon(n.notification_type)}</div>

                    <div className="flex-1 min-w-0 pr-4">
                      <div className="flex items-center justify-between gap-1">
                        <p
                          className={`text-xs truncate ${
                            isUnread ? "font-bold text-[#142A3B]" : "font-medium text-[#4A5568]"
                          }`}
                        >
                          {n.title}
                        </p>
                        <span className="text-[10px] text-[#526277] whitespace-nowrap">
                          {formatTimeAgo(n.created_at)}
                        </span>
                      </div>

                      <p className="text-[11px] text-[#526277] mt-0.5 line-clamp-2 leading-relaxed">
                        {n.message}
                      </p>

                      {/* Action Pill */}
                      <div className="mt-2 flex items-center justify-between">
                        <span className="text-[10px] font-semibold text-[#285C4D] flex items-center gap-1 group-hover:underline">
                          <span>Review Details</span>
                          <IconArrowUpRight className="w-3 h-3" />
                        </span>

                        {isUnread && (
                          <span className="w-2 h-2 rounded-full bg-[#DC2626]" title="Unread" />
                        )}
                      </div>
                    </div>

                    {/* Dismiss Button */}
                    <button
                      type="button"
                      onClick={(e) => handleDismiss(e, n.notification_id)}
                      className="absolute top-2.5 right-2 p-1 text-[#526277] hover:text-[#A91D1D] rounded transition-colors opacity-0 group-hover:opacity-100 focus-visible:opacity-100"
                      title="Dismiss alert"
                    >
                      <IconX className="w-3.5 h-3.5" />
                    </button>
                  </div>
                );
              })
            )}
          </div>
        </div>
      )}
    </div>
  );
}
