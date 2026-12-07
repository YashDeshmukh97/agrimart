import React, { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  AlertCircle,
  CheckCircle2,
  Loader2,
  PlusCircle,
  RefreshCw,
  ShieldCheck,
  Truck,
} from 'lucide-react';
import { ApiError } from '../../api/client';
import {
  AdminLogisticsSummary,
  assignTransporter,
  createTransporterAccount,
  DeliverySummary,
  getAdminDeliveries,
  getAdminLogisticsSummary,
  getAdminTransporters,
  reassignTransporter,
  TransporterAccountStatus,
  TransporterSummary,
  TransporterVehicleType,
  updateTransporterStatus,
} from '../../api/logistics';
import { DashboardLayout } from '../../components/layout/DashboardLayout';
import { EmptyState } from '../../components/ui/EmptyState';
import { FilterPanel } from '../../components/ui/FilterPanel';
import { LoadingSpinner } from '../../components/ui/LoadingSpinner';
import { Modal } from '../../components/ui/Modal';
import { PageHeader } from '../../components/ui/PageHeader';
import { SearchBar } from '../../components/ui/SearchBar';
import { StatCard } from '../../components/ui/StatCard';
import { useLanguage } from '../../context/LanguageContext';
import { useToast } from '../../context/ToastContext';
import { getAdminDeliveryDetailPath } from '../../routes/routeConfig';
import { formatStatusLabel, getStatusBadgeStyle } from '../../utils/formatters';

export const AdminLogisticsPage: React.FC = () => {
  const { t } = useLanguage();
  const { showToast } = useToast();

  const [summary, setSummary] = useState<AdminLogisticsSummary | null>(null);
  const [deliveries, setDeliveries] = useState<DeliverySummary[]>([]);
  const [transporters, setTransporters] = useState<TransporterSummary[]>([]);
  const [statusFilter, setStatusFilter] = useState('all');
  const [search, setSearch] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Assign/Reassign Modal
  const [assignDelivery, setAssignDelivery] = useState<DeliverySummary | null>(null);
  const [selectedTransporterId, setSelectedTransporterId] = useState('');
  const [assignPickupAt, setAssignPickupAt] = useState('');
  const [assignNote, setAssignNote] = useState('');
  const [savingAssign, setSavingAssign] = useState(false);

  // Onboard Transporter Modal
  const [onboardOpen, setOnboardOpen] = useState(false);
  const [tName, setTName] = useState('');
  const [tPhone, setTPhone] = useState('');
  const [tPassword, setTPassword] = useState('');
  const [tBusiness, setTBusiness] = useState('');
  const [tVehicleType, setTVehicleType] = useState<TransporterVehicleType>('mini_truck');
  const [tVehicleRef, setTVehicleRef] = useState('');
  const [tDistrict, setTDistrict] = useState('Nashik');
  const [tState, setTState] = useState('Maharashtra');
  const [tRegions, setTRegions] = useState('Nashik, Pune, Maharashtra');
  const [tActivateNow, setTActivateNow] = useState(true);
  const [savingTransporter, setSavingTransporter] = useState(false);

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [sumRes, delRes, tpRes] = await Promise.all([
        getAdminLogisticsSummary(),
        getAdminDeliveries({
          status: statusFilter !== 'all' ? statusFilter : undefined,
          search: search.trim() || undefined,
          page_size: 20,
        }),
        getAdminTransporters(),
      ]);
      setSummary(sumRes);
      setDeliveries(delRes.items);
      setTransporters(tpRes);
      const firstActive = tpRes.find((x) => x.account_status === 'active');
      if (firstActive && !selectedTransporterId) {
        setSelectedTransporterId(firstActive.user_id);
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to load logistics data.');
    } finally {
      setLoading(false);
    }
  }, [search, selectedTransporterId, statusFilter]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const handleAssignSubmit = async () => {
    if (!assignDelivery || !selectedTransporterId || savingAssign) return;
    setSavingAssign(true);
    try {
      const payload = {
        transporter_id: selectedTransporterId,
        scheduled_pickup_at: assignPickupAt ? new Date(assignPickupAt).toISOString() : null,
        note: assignNote.trim() || null,
      };
      if (assignDelivery.transporter) {
        await reassignTransporter(assignDelivery.id, payload);
      } else {
        await assignTransporter(assignDelivery.id, payload);
      }
      showToast({
        type: 'success',
        title: assignDelivery.transporter ? 'Transporter Reassigned' : 'Transporter Assigned',
        description: assignDelivery.delivery_reference,
      });
      setAssignDelivery(null);
      setAssignNote('');
      setAssignPickupAt('');
      await loadAll();
    } catch (err) {
      showToast({
        type: 'error',
        title: 'Assignment Failed',
        description: err instanceof ApiError ? err.message : 'Could not assign transporter.',
      });
    } finally {
      setSavingAssign(false);
    }
  };

  const handleCreateTransporter = async (e: React.FormEvent) => {
    e.preventDefault();
    if (savingTransporter) return;
    setSavingTransporter(true);
    try {
      await createTransporterAccount({
        full_name: tName.trim(),
        phone: tPhone.trim(),
        password: tPassword,
        state: tState.trim(),
        district: tDistrict.trim(),
        transport_business_name: tBusiness.trim(),
        vehicle_type: tVehicleType,
        vehicle_registration_ref: tVehicleRef.trim(),
        service_regions: tRegions
          .split(',')
          .map((s) => s.trim())
          .filter(Boolean),
        activate_immediately: tActivateNow,
      });
      showToast({
        type: 'success',
        title: 'Transporter Onboarded',
        description: tName.trim(),
      });
      setOnboardOpen(false);
      setTName('');
      setTPhone('');
      setTPassword('');
      setTBusiness('');
      setTVehicleRef('');
      await loadAll();
    } catch (err) {
      showToast({
        type: 'error',
        title: 'Onboarding Failed',
        description: err instanceof ApiError ? err.message : 'Could not onboard transporter.',
      });
    } finally {
      setSavingTransporter(false);
    }
  };

  const handleToggleTransporterStatus = async (
    transporterId: string,
    nextStatus: TransporterAccountStatus
  ) => {
    try {
      await updateTransporterStatus(transporterId, { account_status: nextStatus });
      showToast({
        type: 'success',
        title: 'Transporter Status Updated',
        description: formatStatusLabel(nextStatus),
      });
      await loadAll();
    } catch (err) {
      showToast({
        type: 'error',
        title: 'Status Update Failed',
        description: err instanceof ApiError ? err.message : 'Error',
      });
    }
  };

  const activeTransporters = transporters.filter((x) => x.account_status === 'active');

  return (
    <DashboardLayout role="admin">
      <PageHeader
        title={t.logistics.adminTitle}
        subtitle={t.logistics.subtitleAdmin}
        actions={
          <button
            type="button"
            onClick={() => setOnboardOpen(true)}
            className="mm-btn-primary text-xs"
          >
            <PlusCircle className="h-4 w-4" />
            <span>{t.logistics.onboardTransporterBtn}</span>
          </button>
        }
      />

      {loading && !summary ? (
        <LoadingSpinner label={t.common.loadingData} />
      ) : error ? (
        <div className="mm-card flex flex-col items-center justify-center p-8 text-center">
          <AlertCircle className="h-8 w-8 text-red-600" />
          <p className="mt-3 text-sm font-bold text-slate-900">{error}</p>
          <button type="button" onClick={() => void loadAll()} className="mm-btn-primary mt-4">
            <RefreshCw className="h-4 w-4" />
            <span>{t.common.retry}</span>
          </button>
        </div>
      ) : (
        <div className="space-y-6">
          {summary && (
            <div className="grid grid-cols-2 gap-4 xl:grid-cols-4">
              <StatCard
                label="Pending Assignment"
                value={summary.pending_assignment}
                helperText={`${summary.total_deliveries} total deliveries`}
                icon={<Truck className="h-5 w-5" />}
                accent="gold"
                isDemo={false}
              />
              <StatCard
                label="Assigned & In Transit"
                value={summary.assigned_deliveries + summary.in_transit_deliveries}
                helperText={`${summary.in_transit_deliveries} in transit`}
                icon={<Truck className="h-5 w-5" />}
                accent="forest"
                isDemo={false}
              />
              <StatCard
                label="Completed / Failed"
                value={summary.completed_deliveries}
                helperText={`${summary.failed_deliveries} failed`}
                icon={<CheckCircle2 className="h-5 w-5" />}
                accent="leaf"
                isDemo={false}
              />
              <StatCard
                label="Active Transporters"
                value={summary.active_transporters}
                helperText={`${summary.pending_transporter_verification} pending verification`}
                icon={<ShieldCheck className="h-5 w-5" />}
                accent="forest"
                isDemo={false}
              />
            </div>
          )}

          {/* Deliveries Dispatch Queue */}
          <div className="mm-card p-5 space-y-4">
            <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
              <h2 className="text-base font-extrabold text-forest-900">
                Delivery Dispatch Queue
              </h2>
              <div className="w-full sm:max-w-xs">
                <SearchBar
                  value={search}
                  onChange={setSearch}
                  placeholder={t.logistics.searchPlaceholder}
                />
              </div>
            </div>

            <FilterPanel
              onReset={() => {
                setSearch('');
                setStatusFilter('all');
              }}
              fields={[
                {
                  key: 'status',
                  label: 'Status',
                  value: statusFilter,
                  onChange: setStatusFilter,
                  options: [
                    { label: t.logistics.allStatuses, value: 'all' },
                    { label: t.logistics.statusAwaitingTransporter, value: 'awaiting_transporter' },
                    { label: t.logistics.statusAssigned, value: 'assigned' },
                    { label: t.logistics.statusPickupScheduled, value: 'pickup_scheduled' },
                    { label: t.logistics.statusReadyForPickup, value: 'ready_for_pickup' },
                    { label: t.logistics.statusInTransit, value: 'in_transit' },
                    { label: t.logistics.statusDelivered, value: 'delivered' },
                    { label: t.logistics.statusCompleted, value: 'completed' },
                    { label: t.logistics.statusFailed, value: 'failed' },
                  ],
                },
              ]}
            />

            {deliveries.length === 0 ? (
              <EmptyState title={t.logistics.adminTitle} description={t.logistics.emptyAdmin} />
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-slate-200 text-slate-500">
                      <th className="py-2 pr-3 font-bold">Ref / Order</th>
                      <th className="py-2 pr-3 font-bold">Route</th>
                      <th className="py-2 pr-3 font-bold">Method</th>
                      <th className="py-2 pr-3 font-bold">Transporter</th>
                      <th className="py-2 pr-3 font-bold">Status</th>
                      <th className="py-2 font-bold">Actions</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {deliveries.map((d) => {
                      const canAssign =
                        d.delivery_method === 'transporter_delivery' &&
                        !d.transporter &&
                        ['awaiting_transporter', 'requested'].includes(d.status);
                      const canReassign =
                        d.delivery_method === 'transporter_delivery' &&
                        Boolean(d.transporter) &&
                        ['assigned', 'pickup_scheduled', 'ready_for_pickup'].includes(d.status);

                      return (
                        <tr key={d.id}>
                          <td className="py-3 pr-3">
                            <p className="font-extrabold text-forest-900">{d.delivery_reference}</p>
                            <p className="text-slate-500">
                              {d.order_number} • {d.crop_name}
                            </p>
                          </td>
                          <td className="py-3 pr-3">
                            {d.pickup_address_snapshot.district} →{' '}
                            {d.delivery_address_snapshot?.district ?? d.pickup_address_snapshot.district}
                          </td>
                          <td className="py-3 pr-3">{formatStatusLabel(d.delivery_method)}</td>
                          <td className="py-3 pr-3">
                            {d.transporter
                              ? `${d.transporter.display_name} (${d.transporter.vehicle_registration_ref})`
                              : '—'}
                          </td>
                          <td className="py-3 pr-3">
                            <span
                              className={`inline-flex rounded-full border px-2 py-0.5 font-bold ${getStatusBadgeStyle(d.status)}`}
                            >
                              {formatStatusLabel(d.status)}
                            </span>
                          </td>
                          <td className="py-3">
                            <div className="flex flex-wrap gap-2">
                              {(canAssign || canReassign) && (
                                <button
                                  type="button"
                                  onClick={() => {
                                    setAssignDelivery(d);
                                    if (activeTransporters.length > 0 && !selectedTransporterId) {
                                      setSelectedTransporterId(activeTransporters[0].user_id);
                                    }
                                  }}
                                  className="mm-btn-primary px-2.5 py-1.5 min-h-[32px] text-[11px]"
                                >
                                  {canReassign
                                    ? t.logistics.reassignTransporterBtn
                                    : t.logistics.assignTransporterBtn}
                                </button>
                              )}
                              <Link
                                to={getAdminDeliveryDetailPath(d.id)}
                                className="mm-btn-secondary px-2.5 py-1.5 min-h-[32px] text-[11px]"
                              >
                                Inspect
                              </Link>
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

          {/* Registered Transporters Roster */}
          <div className="mm-card p-5 space-y-4">
            <h2 className="text-base font-extrabold text-forest-900">
              Verified & Onboarding Transporters ({transporters.length})
            </h2>
            {transporters.length === 0 ? (
              <p className="text-xs text-slate-500">No transporters onboarded yet.</p>
            ) : (
              <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                {transporters.map((tp) => (
                  <div
                    key={tp.user_id}
                    className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-100 bg-offwhite/70 p-3.5 text-xs"
                  >
                    <div>
                      <p className="font-extrabold text-forest-900">
                        {tp.display_name} • {tp.transport_business_name}
                      </p>
                      <p className="text-slate-600">
                        {formatStatusLabel(tp.vehicle_type)} ({tp.vehicle_registration_ref}) •{' '}
                        {tp.phone_number}
                      </p>
                      <p className="text-slate-500">
                        Regions: {tp.service_regions.join(', ')}
                      </p>
                    </div>
                    <div className="flex flex-wrap items-center gap-2">
                      <span
                        className={`inline-flex rounded-full border px-2 py-0.5 font-bold ${getStatusBadgeStyle(tp.account_status)}`}
                      >
                        {formatStatusLabel(tp.account_status)}
                      </span>
                      {tp.account_status !== 'active' ? (
                        <button
                          type="button"
                          onClick={() => void handleToggleTransporterStatus(tp.user_id, 'active')}
                          className="mm-btn-primary px-2.5 py-1 min-h-[30px] text-[11px]"
                        >
                          Activate
                        </button>
                      ) : (
                        <button
                          type="button"
                          onClick={() =>
                            void handleToggleTransporterStatus(tp.user_id, 'suspended')
                          }
                          className="rounded-xl border border-red-200 bg-red-50 px-2.5 py-1 text-[11px] font-bold text-red-700"
                        >
                          Suspend
                        </button>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}

      {/* Assign / Reassign Modal */}
      <Modal
        isOpen={Boolean(assignDelivery)}
        onClose={() => !savingAssign && setAssignDelivery(null)}
        title={
          assignDelivery?.transporter
            ? t.logistics.reassignTransporterBtn
            : t.logistics.assignTransporterBtn
        }
        footer={
          <>
            <button
              type="button"
              disabled={savingAssign}
              onClick={() => setAssignDelivery(null)}
              className="mm-btn-secondary"
            >
              {t.orders.cancelAction}
            </button>
            <button
              type="button"
              disabled={savingAssign || !selectedTransporterId}
              onClick={() => void handleAssignSubmit()}
              className="mm-btn-primary"
            >
              {savingAssign && <Loader2 className="h-4 w-4 animate-spin" />}
              <span>{t.orders.confirmAction}</span>
            </button>
          </>
        }
      >
        <div className="space-y-3 text-xs text-slate-700">
          <div>
            <label className="mb-1 block font-semibold">Eligible Active Transporter</label>
            <select
              value={selectedTransporterId}
              onChange={(e) => setSelectedTransporterId(e.target.value)}
              className="mm-input"
            >
              {activeTransporters.map((tp) => (
                <option key={tp.user_id} value={tp.user_id}>
                  {tp.display_name} ({tp.vehicle_registration_ref}) — {tp.service_regions.join(', ')}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="mb-1 block font-semibold">{t.logistics.scheduledPickupLabel}</label>
            <input
              type="datetime-local"
              value={assignPickupAt}
              onChange={(e) => setAssignPickupAt(e.target.value)}
              className="mm-input"
            />
          </div>
          <div>
            <label className="mb-1 block font-semibold">Dispatch Note</label>
            <input
              type="text"
              value={assignNote}
              onChange={(e) => setAssignNote(e.target.value)}
              className="mm-input"
            />
          </div>
        </div>
      </Modal>

      {/* Onboard Transporter Modal */}
      <Modal
        isOpen={onboardOpen}
        onClose={() => !savingTransporter && setOnboardOpen(false)}
        title={t.logistics.onboardTransporterBtn}
      >
        <form onSubmit={(e) => void handleCreateTransporter(e)} className="space-y-3 text-xs">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <label className="mb-1 block font-semibold">Driver / Owner Name</label>
              <input
                type="text"
                required
                value={tName}
                onChange={(e) => setTName(e.target.value)}
                className="mm-input"
              />
            </div>
            <div>
              <label className="mb-1 block font-semibold">10-Digit Mobile</label>
              <input
                type="tel"
                required
                value={tPhone}
                onChange={(e) => setTPhone(e.target.value)}
                className="mm-input"
              />
            </div>
            <div>
              <label className="mb-1 block font-semibold">Initial Password</label>
              <input
                type="password"
                required
                minLength={8}
                value={tPassword}
                onChange={(e) => setTPassword(e.target.value)}
                className="mm-input"
              />
            </div>
            <div>
              <label className="mb-1 block font-semibold">Transport Business Name</label>
              <input
                type="text"
                required
                value={tBusiness}
                onChange={(e) => setTBusiness(e.target.value)}
                className="mm-input"
              />
            </div>
            <div>
              <label className="mb-1 block font-semibold">Vehicle Type</label>
              <select
                value={tVehicleType}
                onChange={(e) => setTVehicleType(e.target.value as TransporterVehicleType)}
                className="mm-input"
              >
                <option value="mini_truck">Mini Truck</option>
                <option value="pickup_van">Pickup Van</option>
                <option value="tractor_trolley">Tractor Trolley</option>
                <option value="heavy_truck">Heavy Truck</option>
                <option value="tempo">Tempo</option>
                <option value="other">Other</option>
              </select>
            </div>
            <div>
              <label className="mb-1 block font-semibold">Vehicle Reg. Ref</label>
              <input
                type="text"
                required
                placeholder="MH-15-TR-1020"
                value={tVehicleRef}
                onChange={(e) => setTVehicleRef(e.target.value)}
                className="mm-input"
              />
            </div>
            <div>
              <label className="mb-1 block font-semibold">{t.orders.districtLabel}</label>
              <input
                type="text"
                required
                value={tDistrict}
                onChange={(e) => setTDistrict(e.target.value)}
                className="mm-input"
              />
            </div>
            <div>
              <label className="mb-1 block font-semibold">{t.orders.stateLabel}</label>
              <input
                type="text"
                required
                value={tState}
                onChange={(e) => setTState(e.target.value)}
                className="mm-input"
              />
            </div>
            <div className="sm:col-span-2">
              <label className="mb-1 block font-semibold">Service Regions (comma-separated)</label>
              <input
                type="text"
                value={tRegions}
                onChange={(e) => setTRegions(e.target.value)}
                className="mm-input"
              />
            </div>
          </div>

          <label className="inline-flex items-center gap-2 font-semibold text-slate-700">
            <input
              type="checkbox"
              checked={tActivateNow}
              onChange={(e) => setTActivateNow(e.target.checked)}
            />
            <span>Verify & Activate Immediately</span>
          </label>

          <div className="flex justify-end gap-2 pt-2">
            <button
              type="button"
              disabled={savingTransporter}
              onClick={() => setOnboardOpen(false)}
              className="mm-btn-secondary"
            >
              {t.orders.cancelAction}
            </button>
            <button type="submit" disabled={savingTransporter} className="mm-btn-primary">
              {savingTransporter && <Loader2 className="h-4 w-4 animate-spin" />}
              <span>{t.logistics.onboardTransporterBtn}</span>
            </button>
          </div>
        </form>
      </Modal>
    </DashboardLayout>
  );
};
