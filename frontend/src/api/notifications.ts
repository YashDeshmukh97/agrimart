import { apiRequest } from './client';

export interface UserNotification {
  id: string;
  type: string;
  title: string;
  message: string;
  reference_type: string | null;
  reference_id: string | null;
  is_read: boolean;
  created_at: string;
}

export interface NotificationListResponse {
  items: UserNotification[];
  unread_count: number;
  total: number;
}

export function getNotifications(limit = 20): Promise<NotificationListResponse> {
  return apiRequest<NotificationListResponse>(`/notifications?limit=${limit}`);
}

export function markNotificationRead(notificationId: string): Promise<UserNotification> {
  return apiRequest<UserNotification>(`/notifications/${notificationId}/read`, {
    method: 'PATCH',
  });
}

export function markAllNotificationsRead(): Promise<{ message: string }> {
  return apiRequest<{ message: string }>('/notifications/read-all', {
    method: 'POST',
  });
}
