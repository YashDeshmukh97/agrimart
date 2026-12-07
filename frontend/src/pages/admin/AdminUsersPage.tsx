import React, { useCallback, useEffect, useState } from 'react';
import { RefreshCw, ShieldAlert, UserCheck } from 'lucide-react';
import {
  AdminUserDetail,
  AdminUserSummary,
  getAdminUserDetail,
  getAdminUsers,
  updateAdminUserStatus,
  UserStatusAction,
} from '../../api/admin';
import { ApiError } from '../../api/client';
import { DashboardLayout } from '../../components/layout/DashboardLayout';
import { DataTable, TableColumn } from '../../components/ui/DataTable';
import { LoadingSpinner } from '../../components/ui/LoadingSpinner';
import { Modal } from '../../components/ui/Modal';
import { PageHeader } from '../../components/ui/PageHeader';
import { SearchBar } from '../../components/ui/SearchBar';
import { useAuth } from '../../context/AuthContext';
import { useLanguage } from '../../context/LanguageContext';
import { useToast } from '../../context/ToastContext';
import { formatINR, formatStatusLabel, getStatusBadgeStyle } from '../../utils/formatters';

export const AdminUsersPage: React.FC = () => {
  const { t } = useLanguage();
  const { user: currentUser } = useAuth();
  const { showToast } = useToast();

  const [items, setItems] = useState<AdminUserSummary[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);

  const [search, setSearch] = useState('');
  const [roleFilter, setRoleFilter] = useState('all');
  const [activeFilter, setActiveFilter] = useState('all');
  const [fromDate, setFromDate] = useState('');
  const [toDate, setToDate] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [detail, setDetail] = useState<AdminUserDetail | null>(null);
  const [loadingDetail, setLoadingDetail] = useState(false);

  const [actionTarget, setActionTarget] = useState<{
    user: AdminUserSummary;
    action: UserStatusAction;
  } | null>(null);
  const [actionReason, setActionReason] = useState('');
  const [submitting, setSubmitting] = useState(false);

  const loadUsers = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await getAdminUsers({
        search,
        role: roleFilter,
        is_active: activeFilter,
        from_date: fromDate || undefined,
        to_date: toDate || undefined,
        page,
        page_size: 15,
      });
      setItems(res.items);
      setTotal(res.total);
      setTotalPages(res.total_pages);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed to load user directory.');
    } finally {
      setLoading(false);
    }
  }, [search, roleFilter, activeFilter, fromDate, toDate, page]);

  useEffect(() => {
    void loadUsers();
  }, [loadUsers]);

  const handleOpenDetail = async (userId: string) => {
    setLoadingDetail(true);
    try {
      setDetail(await getAdminUserDetail(userId));
    } catch (err) {
      showToast({
        type: 'error',
        title: 'Load Failed',
        description: err instanceof ApiError ? err.message : 'Unable to fetch user details.',
      });
    } finally {
      setLoadingDetail(false);
    }
  };

  const handleStatusSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!actionTarget || actionReason.trim().length < 3 || submitting) return;
    setSubmitting(true);
    try {
      await updateAdminUserStatus(actionTarget.user.id, {
        action: actionTarget.action,
        reason: actionReason.trim(),
      });
      showToast({
        type: 'success',
        title: 'Account Updated',
        description: `${actionTarget.user.full_name} updated (${actionTarget.action}).`,
      });
      setActionTarget(null);
      setActionReason('');
      await loadUsers();
      if (detail?.user.id === actionTarget.user.id) {
        await handleOpenDetail(actionTarget.user.id);
      }
    } catch (err) {
      showToast({
        type: 'error',
        title: 'Action Blocked',
        description: err instanceof ApiError ? err.message : 'Unable to update user status.',
      });
    } finally {
      setSubmitting(false);
    }
  };

  const columns: TableColumn<AdminUserSummary>[] = [
    {
      key: 'name',
      header: 'User',
      render: (row) => (
        <div>
          <p className="font-bold text-forest-900">{row.full_name}</p>
          <p className="text-xs text-slate-500">{row.phone}{row.email ? ` • ${row.email}` : ''}</p>
        </div>
      ),
    },
    { key: 'role', header: 'Role', render: (row) => <span className="capitalize font-semibold">{row.role}</span> },
    { key: 'location', header: 'Location', render: (row) => `${row.district}, ${row.state}` },
    {
      key: 'status',
      header: 'Account',
      render: (row) => (
        <span
          className={`inline-flex rounded-full border px-2.5 py-0.5 text-xs font-bold ${
            row.is_active ? getStatusBadgeStyle('active') : getStatusBadgeStyle('suspended')
          }`}
        >
          {row.is_active ? 'Active' : 'Inactive / Suspended'}
        </span>
      ),
    },
    {
      key: 'kyc',
      header: 'Verification',
      render: (row) => (
        <span
          className={`inline-flex rounded-full border px-2.5 py-0.5 text-xs font-bold ${getStatusBadgeStyle(row.verification_status)}`}
        >
          {formatStatusLabel(row.verification_status)}
        </span>
      ),
    },
    {
      key: 'actions',
      header: 'Actions',
      align: 'right',
      render: (row) => (
        <div className="flex flex-wrap justify-end gap-1.5">
          <button
            type="button"
            onClick={() => void handleOpenDetail(row.id)}
            className="rounded-lg border border-forest-200 px-2.5 py-1 text-xs font-bold text-forest hover:bg-forest-50"
          >
            {t.admin.inspect}
          </button>
          {row.id !== currentUser?.id && (
            row.is_active ? (
              <button
                type="button"
                onClick={() => {
                  setActionTarget({ user: row, action: 'suspend' });
                  setActionReason('');
                }}
                className="rounded-lg border border-red-200 px-2.5 py-1 text-xs font-bold text-red-700 hover:bg-red-50"
              >
                Suspend
              </button>
            ) : (
              <button
                type="button"
                onClick={() => {
                  setActionTarget({ user: row, action: 'reactivate' });
                  setActionReason('');
                }}
                className="rounded-lg border border-emerald-200 px-2.5 py-1 text-xs font-bold text-emerald-700 hover:bg-emerald-50"
              >
                Reactivate
              </button>
            )
          )}
        </div>
      ),
    },
  ];

  return (
    <DashboardLayout role="admin">
      <PageHeader
        title={t.admin.usersTitle}
        subtitle={t.admin.usersSubtitle}
        actions={
          <button type="button" onClick={() => void loadUsers()} className="mm-btn-secondary">
            <RefreshCw className={`h-4 w-4 ${loading ? 'animate-spin' : ''}`} />
            <span>{t.admin.refresh}</span>
          </button>
        }
      />

      <div className="mm-card mb-6 flex flex-wrap items-center gap-3 p-4">
        <div className="w-full sm:w-64">
          <SearchBar
            value={search}
            onChange={(val) => {
              setSearch(val);
              setPage(1);
            }}
            placeholder="Name, phone, or email..."
          />
        </div>
        <select
          aria-label="Filter role"
          value={roleFilter}
          onChange={(e) => {
            setRoleFilter(e.target.value);
            setPage(1);
          }}
          className="mm-input sm:w-40"
        >
          <option value="all">All Roles</option>
          <option value="farmer">Farmer</option>
          <option value="buyer">Buyer</option>
          <option value="transporter">Transporter</option>
          <option value="admin">Admin</option>
        </select>
        <select
          aria-label="Filter active state"
          value={activeFilter}
          onChange={(e) => {
            setActiveFilter(e.target.value);
            setPage(1);
          }}
          className="mm-input sm:w-40"
        >
          <option value="all">All Accounts</option>
          <option value="true">Active Only</option>
          <option value="false">Inactive / Suspended</option>
        </select>
        <input
          type="date"
          aria-label="From date"
          value={fromDate}
          onChange={(e) => {
            setFromDate(e.target.value);
            setPage(1);
          }}
          className="mm-input sm:w-40"
        />
        <input
          type="date"
          aria-label="To date"
          value={toDate}
          onChange={(e) => {
            setToDate(e.target.value);
            setPage(1);
          }}
          className="mm-input sm:w-40"
        />
      </div>

      {error && (
        <div className="mb-4 rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700">
          {error}
        </div>
      )}

      {loading ? (
        <div className="flex min-h-[220px] items-center justify-center">
          <LoadingSpinner size="lg" label={t.admin.loading} />
        </div>
      ) : (
        <div className="space-y-4">
          <DataTable
            columns={columns}
            data={items}
            rowKey={(row) => row.id}
            emptyTitle={t.admin.empty}
          />
          <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-600">
            <span>Total matching accounts: {total}</span>
            <div className="flex items-center gap-2">
              <button
                type="button"
                disabled={page <= 1}
                onClick={() => setPage((p) => p - 1)}
                className="mm-btn-secondary px-3 py-1.5 disabled:opacity-50"
              >
                {t.admin.previous}
              </button>
              <span>
                {t.admin.pageOf} {page} / {totalPages}
              </span>
              <button
                type="button"
                disabled={page >= totalPages}
                onClick={() => setPage((p) => p + 1)}
                className="mm-btn-secondary px-3 py-1.5 disabled:opacity-50"
              >
                {t.admin.next}
              </button>
            </div>
          </div>
        </div>
      )}

      <Modal
        isOpen={Boolean(detail || loadingDetail)}
        onClose={() => setDetail(null)}
        title={detail ? `User Activity — ${detail.user.full_name}` : 'Loading...'}
        maxWidthClass="max-w-2xl"
      >
        {loadingDetail || !detail ? (
          <div className="py-8 text-center text-sm text-slate-500">{t.admin.loading}</div>
        ) : (
          <div className="space-y-4 text-xs">
            <div className="grid grid-cols-2 gap-3 rounded-xl bg-offwhite p-3.5 sm:grid-cols-4">
              <div>
                <p className="text-slate-500">Listings</p>
                <p className="font-extrabold text-forest-900">{detail.activity.listings_count}</p>
              </div>
              <div>
                <p className="text-slate-500">Bids</p>
                <p className="font-extrabold text-forest-900">{detail.activity.bids_count}</p>
              </div>
              <div>
                <p className="text-slate-500">Orders (B / F)</p>
                <p className="font-extrabold text-forest-900">
                  {detail.activity.orders_as_buyer_count} / {detail.activity.orders_as_farmer_count}
                </p>
              </div>
              <div>
                <p className="text-slate-500">Active Sessions</p>
                <p className="font-extrabold text-forest-900">{detail.activity.active_refresh_sessions}</p>
              </div>
            </div>

            {detail.recent_orders.length > 0 && (
              <div>
                <h3 className="mb-1.5 font-bold text-forest-900">Recent Linked Orders</h3>
                <div className="space-y-1.5">
                  {detail.recent_orders.map((o) => (
                    <div key={o.id} className="flex items-center justify-between rounded-lg border border-slate-200 px-3 py-2">
                      <span className="font-semibold text-forest-900">
                        {o.order_number} • {o.crop_name}
                      </span>
                      <span>
                        {formatINR(Number(o.total_amount))} • {formatStatusLabel(o.status)}
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {detail.recent_audit_logs.length > 0 && (
              <div>
                <h3 className="mb-1.5 font-bold text-forest-900">Administrative History</h3>
                <div className="space-y-1.5">
                  {detail.recent_audit_logs.map((log) => (
                    <div key={log.id} className="rounded-lg bg-slate-50 px-3 py-2">
                      <p className="font-bold text-slate-800">
                        {log.action} ({log.outcome}) — {log.admin_name}
                      </p>
                      <p className="text-[11px] text-slate-500">
                        {new Date(log.created_at).toLocaleString('en-IN')}
                      </p>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}
      </Modal>

      <Modal
        isOpen={Boolean(actionTarget)}
        onClose={() => setActionTarget(null)}
        title={t.admin.confirmAction}
        maxWidthClass="max-w-md"
      >
        {actionTarget && (
          <form onSubmit={(e) => void handleStatusSubmit(e)} className="space-y-4 text-xs">
            <div className="flex items-start gap-2 rounded-xl border border-amber-200 bg-amber-50 p-3 text-amber-900">
              {actionTarget.action === 'suspend' || actionTarget.action === 'deactivate' ? (
                <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0" />
              ) : (
                <UserCheck className="mt-0.5 h-4 w-4 shrink-0" />
              )}
              <p>
                Confirm <strong>{actionTarget.action.toUpperCase()}</strong> for{' '}
                <strong>{actionTarget.user.full_name}</strong> ({actionTarget.user.role}). Active
                refresh tokens are revoked immediately on suspension/deactivation without deleting
                transaction history.
              </p>
            </div>
            <div>
              <label htmlFor="user-action-reason" className="mb-1 block font-bold text-slate-700">
                {t.admin.reasonLabel}
              </label>
              <textarea
                id="user-action-reason"
                required
                minLength={3}
                maxLength={500}
                rows={3}
                value={actionReason}
                onChange={(e) => setActionReason(e.target.value)}
                placeholder="Document justification for the audit log..."
                className="mm-input"
              />
            </div>
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setActionTarget(null)}
                className="mm-btn-secondary"
              >
                Cancel
              </button>
              <button type="submit" disabled={submitting} className="mm-btn-primary">
                {submitting ? 'Applying...' : 'Confirm'}
              </button>
            </div>
          </form>
        )}
      </Modal>
    </DashboardLayout>
  );
};
