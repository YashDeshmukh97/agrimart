import React, { useCallback, useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Bell, CheckCheck } from 'lucide-react';
import {
  getNotifications,
  markAllNotificationsRead,
  markNotificationRead,
  UserNotification,
} from '../../api/notifications';
import { useLanguage } from '../../context/LanguageContext';
import { useToast } from '../../context/ToastContext';
import { useLivePolling } from '../../hooks/useLivePolling';
import { formatDate } from '../../utils/formatters';
import {
  getAdminDeliveryDetailPath,
  getBuyerBidDetailPath,
  getBuyerDeliveryDetailPath,
  getBuyerOrderDetailPath,
  getFarmerBidDetailPath,
  getFarmerDeliveryDetailPath,
  getFarmerOrderDetailPath,
  getTransporterDeliveryDetailPath,
  ROUTES,
} from '../../routes/routeConfig';
import { UserRole } from '../../types';

interface NotificationBellProps {
  role: UserRole;
}

export const NotificationBell: React.FC<NotificationBellProps> = ({ role }) => {
  const { t, language } = useLanguage();
  const { showToast } = useToast();
  const navigate = useNavigate();
  const containerRef = useRef<HTMLDivElement>(null);
  const knownIdsRef = useRef<Set<string>>(new Set());
  const initializedRef = useRef(false);

  const [open, setOpen] = useState(false);
  const [items, setItems] = useState<UserNotification[]>([]);
  const [unreadCount, setUnreadCount] = useState(0);

  const navigateForNotification = useCallback(
    (notif: UserNotification) => {
      if (notif.reference_type === 'bid' && notif.reference_id) {
        if (role === 'buyer') {
          navigate(getBuyerBidDetailPath(notif.reference_id));
        } else if (role === 'farmer') {
          navigate(getFarmerBidDetailPath(notif.reference_id));
        } else if (role === 'admin') {
          navigate(ROUTES.ADMIN.BIDS);
        }
      } else if (notif.reference_type === 'order' && notif.reference_id) {
        if (role === 'buyer') {
          navigate(getBuyerOrderDetailPath(notif.reference_id));
        } else if (role === 'farmer') {
          navigate(getFarmerOrderDetailPath(notif.reference_id));
        } else if (role === 'admin') {
          navigate(ROUTES.ADMIN.ORDERS);
        }
      } else if (notif.reference_type === 'delivery' && notif.reference_id) {
        if (role === 'buyer') {
          navigate(getBuyerDeliveryDetailPath(notif.reference_id));
        } else if (role === 'farmer') {
          navigate(getFarmerDeliveryDetailPath(notif.reference_id));
        } else if (role === 'transporter') {
          navigate(getTransporterDeliveryDetailPath(notif.reference_id));
        } else if (role === 'admin') {
          navigate(getAdminDeliveryDetailPath(notif.reference_id));
        }
      } else if (notif.reference_type === 'payment' || notif.reference_type === 'refund') {
        if (role === 'buyer') {
          navigate(ROUTES.BUYER.ORDERS);
        } else if (role === 'farmer') {
          navigate(ROUTES.FARMER.ORDERS);
        } else if (role === 'transporter') {
          navigate(ROUTES.TRANSPORTER.DELIVERIES);
        } else if (role === 'admin') {
          navigate(notif.reference_type === 'payment' ? ROUTES.ADMIN.PAYMENTS : ROUTES.ADMIN.ORDERS);
        }
      }
    },
    [navigate, role]
  );

  const handleNotificationClick = useCallback(
    async (notif: UserNotification) => {
      if (!notif.is_read) {
        try {
          await markNotificationRead(notif.id);
          setItems((prev) =>
            prev.map((item) => (item.id === notif.id ? { ...item, is_read: true } : item))
          );
          setUnreadCount((prev) => Math.max(0, prev - 1));
        } catch {
          // Ignore transient mark-read failure
        }
      }
      setOpen(false);
      navigateForNotification(notif);
    },
    [navigateForNotification]
  );

  const fetchNotifications = useCallback(async () => {
    try {
      const res = await getNotifications(15);
      if (initializedRef.current) {
        const freshUnread = res.items.filter(
          (item) => !item.is_read && !knownIdsRef.current.has(item.id)
        );
        for (const notif of freshUnread.slice(0, 2)) {
          showToast({
            type: 'info',
            title: notif.title,
            description: notif.message,
            onClick: () => void handleNotificationClick(notif),
          });
        }
      }
      for (const item of res.items) {
        knownIdsRef.current.add(item.id);
      }
      initializedRef.current = true;
      setItems(res.items);
      setUnreadCount(res.unread_count);
    } catch {
      // Non-blocking background poll
    }
  }, [handleNotificationClick, showToast]);

  useEffect(() => {
    void fetchNotifications();
  }, [fetchNotifications]);

  useLivePolling(fetchNotifications, { intervalMs: 18000, enabled: true });

  useEffect(() => {
    const handleClickOutside = (event: MouseEvent) => {
      if (
        containerRef.current &&
        !containerRef.current.contains(event.target as Node)
      ) {
        setOpen(false);
      }
    };
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, []);

  const handleToggle = () => {
    const next = !open;
    setOpen(next);
    if (next) {
      void fetchNotifications();
    }
  };

  const handleMarkAll = async () => {
    try {
      await markAllNotificationsRead();
      setItems((prev) => prev.map((item) => ({ ...item, is_read: true })));
      setUnreadCount(0);
    } catch {
      // Ignore transient error
    }
  };

  return (
    <div ref={containerRef} className="relative">
      <button
        type="button"
        onClick={handleToggle}
        aria-label={t.notifications.title}
        aria-expanded={open}
        className="relative flex h-10 w-10 items-center justify-center rounded-xl border border-forest-200 bg-white text-forest transition hover:bg-forest-50"
      >
        <Bell className="h-4 w-4" />
        {unreadCount > 0 && (
          <span className="absolute -right-1 -top-1 flex h-5 min-w-[20px] items-center justify-center rounded-full bg-gold px-1 text-[10px] font-extrabold text-forest-900 shadow-sm">
            {unreadCount > 99 ? '99+' : unreadCount}
          </span>
        )}
      </button>

      {open && (
        <div className="absolute right-0 z-50 mt-2 w-80 max-w-[90vw] rounded-2xl border border-forest-100 bg-white shadow-elevated">
          <div className="flex items-center justify-between border-b border-slate-100 px-4 py-3">
            <span className="text-xs font-extrabold text-forest-900">
              {t.notifications.title} ({unreadCount} {t.notifications.unreadLabel})
            </span>
            {unreadCount > 0 && (
              <button
                type="button"
                onClick={() => void handleMarkAll()}
                className="inline-flex items-center gap-1 text-[11px] font-bold text-leaf-700 hover:underline"
              >
                <CheckCheck className="h-3.5 w-3.5" />
                <span>{t.notifications.markAllRead}</span>
              </button>
            )}
          </div>

          <div className="max-h-80 divide-y divide-slate-100 overflow-y-auto">
            {items.length === 0 ? (
              <p className="px-4 py-6 text-center text-xs text-slate-500">
                {t.notifications.empty}
              </p>
            ) : (
              items.map((notif) => (
                <button
                  key={notif.id}
                  type="button"
                  onClick={() => void handleNotificationClick(notif)}
                  className={`block w-full px-4 py-3 text-left transition hover:bg-offwhite ${
                    notif.is_read ? 'opacity-75' : 'bg-forest-50/40'
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-bold text-forest-900">{notif.title}</span>
                    {!notif.is_read && (
                      <span className="h-2 w-2 shrink-0 rounded-full bg-gold" />
                    )}
                  </div>
                  <p className="mt-1 line-clamp-2 text-[11px] text-slate-600">{notif.message}</p>
                  <p className="mt-1 text-[10px] text-slate-400">
                    {formatDate(notif.created_at, language, { dateStyle: 'medium', timeStyle: 'short' })}
                  </p>
                </button>
              ))
            )}
          </div>
        </div>
      )}
    </div>
  );
};
