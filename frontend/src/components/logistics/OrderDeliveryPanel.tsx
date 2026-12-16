import React, { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { CheckCircle2, Loader2, MapPin, PlusCircle, Truck } from 'lucide-react';
import { ApiError } from '../../api/client';
import {
  BuyerAddress,
  createOrderDelivery,
  DeliveryMethod,
  DeliverySummary,
  getBuyerAddresses,
  getFarmerDeliveries,
  getMyBuyerDeliveries,
} from '../../api/logistics';
import { OrderDetail } from '../../api/orders';
import { useAuth } from '../../context/AuthContext';
import { useLanguage } from '../../context/LanguageContext';
import { useToast } from '../../context/ToastContext';
import {
  getBuyerDeliveryDetailPath,
  getFarmerDeliveryDetailPath,
} from '../../routes/routeConfig';
import { formatStatusLabel, getStatusBadgeStyle } from '../../utils/formatters';

interface OrderDeliveryPanelProps {
  order: OrderDetail;
  role: 'buyer' | 'farmer';
  onOrderUpdated: () => Promise<void> | void;
}

export const OrderDeliveryPanel: React.FC<OrderDeliveryPanelProps> = ({
  order,
  role,
  onOrderUpdated,
}) => {
  const { t } = useLanguage();
  const { user } = useAuth();
  const { showToast } = useToast();

  const [existingDelivery, setExistingDelivery] = useState<DeliverySummary | null>(null);
  const [addresses, setAddresses] = useState<BuyerAddress[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);

  const [method, setMethod] = useState<DeliveryMethod>('buyer_pickup');
  const [selectedAddressId, setSelectedAddressId] = useState<string>('new');
  const [addrLabel, setAddrLabel] = useState('Warehouse');
  const [recipientName, setRecipientName] = useState(user?.full_name ?? '');
  const [recipientPhone, setRecipientPhone] = useState(user?.phone ?? '');
  const [addressLine, setAddressLine] = useState(order.delivery_address || '');
  const [locality, setLocality] = useState('');
  const [city, setCity] = useState(order.delivery_district || '');
  const [district, setDistrict] = useState(order.delivery_district || '');
  const [stateName, setStateName] = useState(order.delivery_state || '');
  const [postalCode, setPostalCode] = useState('');
  const [saveToBook, setSaveToBook] = useState(true);
  const [scheduledPickup, setScheduledPickup] = useState('');
  const [instructions, setInstructions] = useState(order.logistics_notes || '');
  const [submitting, setSubmitting] = useState(false);

  const loadDeliveryState = useCallback(async () => {
    setLoading(true);
    setLoadError(null);
    try {
      const listPromise =
        role === 'buyer'
          ? getMyBuyerDeliveries({ search: order.order_number, page_size: 20 })
          : getFarmerDeliveries({ search: order.order_number, page_size: 20 });

      const addrPromise =
        role === 'buyer' ? getBuyerAddresses().catch(() => [] as BuyerAddress[]) : Promise.resolve([]);

      const [delPage, savedAddrs] = await Promise.all([listPromise, addrPromise]);
      const match =
        delPage.items.find((d) => d.order_id === order.id && d.is_active_attempt) ??
        delPage.items.find((d) => d.order_id === order.id) ??
        null;
      setExistingDelivery(match);
      setAddresses(savedAddrs);
      if (savedAddrs.length > 0) {
        const def = savedAddrs.find((a) => a.is_default) ?? savedAddrs[0];
        setSelectedAddressId(def.id);
      }
    } catch (err) {
      setLoadError(err instanceof ApiError ? err.message : 'Unable to load delivery status.');
    } finally {
      setLoading(false);
    }
  }, [order.id, order.order_number, role]);

  useEffect(() => {
    void loadDeliveryState();
  }, [loadDeliveryState]);

  const handleCreateDelivery = async (e: React.FormEvent) => {
    e.preventDefault();
    if (submitting) return;
    setSubmitting(true);
    try {
      const payload: Parameters<typeof createOrderDelivery>[1] = {
        delivery_method: method,
        scheduled_pickup_at: scheduledPickup
          ? new Date(scheduledPickup).toISOString()
          : null,
        delivery_instructions: instructions.trim() || null,
      };
      if (method === 'transporter_delivery') {
        if (selectedAddressId !== 'new') {
          payload.address_id = selectedAddressId;
        } else {
          payload.address = {
            label: addrLabel.trim() || 'Warehouse',
            recipient_name: recipientName.trim(),
            recipient_phone: recipientPhone.trim(),
            address_line: addressLine.trim(),
            locality: locality.trim() || null,
            city: city.trim(),
            district: district.trim(),
            state: stateName.trim(),
            postal_code: postalCode.trim(),
            delivery_instructions: instructions.trim() || null,
            save_to_address_book: saveToBook,
          };
        }
      }

      const created = await createOrderDelivery(order.id, payload);
      showToast({
        type: 'success',
        title: 'Delivery Request Created',
        description: `${created.delivery_reference} (${formatStatusLabel(created.status)})`,
      });
      await loadDeliveryState();
      await onOrderUpdated();
    } catch (err) {
      showToast({
        type: 'error',
        title: 'Delivery Creation Failed',
        description: err instanceof ApiError ? err.message : 'Unable to create delivery request.',
      });
    } finally {
      setSubmitting(false);
    }
  };

  const detailPath = existingDelivery
    ? role === 'buyer'
      ? getBuyerDeliveryDetailPath(existingDelivery.id)
      : getFarmerDeliveryDetailPath(existingDelivery.id)
    : '#';

  const canCreateNew =
    role === 'buyer' &&
    order.status !== 'cancelled' &&
    order.status !== 'completed' &&
    (!existingDelivery || !existingDelivery.is_active_attempt);

  return (
    <div className="mm-card p-5 space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Truck className="h-4 w-4 text-forest" />
          <h2 className="text-base font-bold text-forest-900">{t.logistics.setupTitle}</h2>
        </div>
        {existingDelivery && (
          <span
            className={`inline-flex rounded-full border px-2.5 py-0.5 text-xs font-bold ${getStatusBadgeStyle(existingDelivery.status)}`}
          >
            {formatStatusLabel(existingDelivery.status)}
          </span>
        )}
      </div>

      {loading ? (
        <p className="text-xs text-slate-500">{t.common.loadingData}</p>
      ) : loadError ? (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
          <span>{loadError}</span>
          <button type="button" onClick={() => void loadDeliveryState()} className="mm-btn-secondary py-1 text-xs">
            {t.common.retry}
          </button>
        </div>
      ) : existingDelivery && existingDelivery.is_active_attempt ? (
        <div className="rounded-xl border border-forest-100 bg-offwhite p-4 text-xs space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <p className="text-[11px] font-bold uppercase tracking-wide text-forest">
                {existingDelivery.delivery_reference}
              </p>
              <p className="font-extrabold text-forest-900 text-sm">
                {existingDelivery.delivery_method === 'buyer_pickup'
                  ? t.logistics.methodBuyerPickup
                  : t.logistics.methodTransporterDelivery}
              </p>
            </div>
            <Link to={detailPath} className="mm-btn-primary text-xs">
              <Truck className="h-4 w-4" />
              <span>{t.logistics.viewDeliveryBtn}</span>
            </Link>
          </div>

          <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 text-slate-700">
            <div className="rounded-lg bg-white p-2.5">
              <p className="font-bold text-slate-500">{t.logistics.pickupLocationTitle}</p>
              <p className="mt-0.5 font-semibold">
                {existingDelivery.pickup_address_snapshot.district},{' '}
                {existingDelivery.pickup_address_snapshot.state}
              </p>
            </div>
            <div className="rounded-lg bg-white p-2.5">
              <p className="font-bold text-slate-500">{t.logistics.transporterCardTitle}</p>
              <p className="mt-0.5 font-semibold">
                {existingDelivery.delivery_method === 'buyer_pickup'
                  ? t.logistics.methodBuyerPickup
                  : existingDelivery.transporter
                    ? `${existingDelivery.transporter.display_name} (${existingDelivery.transporter.vehicle_registration_ref})`
                    : t.logistics.noTransporterYet}
              </p>
            </div>
          </div>
        </div>
      ) : canCreateNew ? (
        <form onSubmit={(e) => void handleCreateDelivery(e)} className="space-y-4 text-xs">
          {existingDelivery && !existingDelivery.is_active_attempt && (
            <div className="flex items-center justify-between rounded-xl border border-amber-200 bg-amber-50 p-3 text-amber-900">
              <span>
                Previous attempt {existingDelivery.delivery_reference} ended as{' '}
                <strong>{formatStatusLabel(existingDelivery.status)}</strong>.
              </span>
              <Link to={detailPath} className="font-bold underline">
                {t.logistics.viewDeliveryBtn}
              </Link>
            </div>
          )}

          <div>
            <p className="mb-2 font-bold text-slate-700">{t.logistics.chooseMethodLabel}</p>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <button
                type="button"
                onClick={() => setMethod('buyer_pickup')}
                className={`rounded-xl border p-3.5 text-left transition ${
                  method === 'buyer_pickup'
                    ? 'border-forest bg-forest-50 ring-1 ring-forest'
                    : 'border-slate-200 bg-white hover:border-forest-200'
                }`}
              >
                <div className="flex items-center justify-between">
                  <span className="font-extrabold text-forest-900">
                    {t.logistics.methodBuyerPickup}
                  </span>
                  {method === 'buyer_pickup' && <CheckCircle2 className="h-4 w-4 text-forest" />}
                </div>
                <p className="mt-1 text-[11px] text-slate-600">
                  {t.logistics.methodBuyerPickupDesc}
                </p>
              </button>

              <button
                type="button"
                onClick={() => setMethod('transporter_delivery')}
                className={`rounded-xl border p-3.5 text-left transition ${
                  method === 'transporter_delivery'
                    ? 'border-forest bg-forest-50 ring-1 ring-forest'
                    : 'border-slate-200 bg-white hover:border-forest-200'
                }`}
              >
                <div className="flex items-center justify-between">
                  <span className="font-extrabold text-forest-900">
                    {t.logistics.methodTransporterDelivery}
                  </span>
                  {method === 'transporter_delivery' && (
                    <CheckCircle2 className="h-4 w-4 text-forest" />
                  )}
                </div>
                <p className="mt-1 text-[11px] text-slate-600">
                  {t.logistics.methodTransporterDeliveryDesc}
                </p>
              </button>
            </div>
          </div>

          {method === 'transporter_delivery' && (
            <div className="space-y-3 rounded-xl border border-slate-200 bg-offwhite/70 p-4">
              <div>
                <label
                  htmlFor="saved-address-select"
                  className="mb-1 block font-bold text-slate-700"
                >
                  {t.logistics.savedAddressLabel}
                </label>
                <select
                  id="saved-address-select"
                  value={selectedAddressId}
                  onChange={(e) => setSelectedAddressId(e.target.value)}
                  className="mm-input bg-white"
                >
                  {addresses.map((addr) => (
                    <option key={addr.id} value={addr.id}>
                      {addr.label} — {addr.address_line}, {addr.city} ({addr.postal_code})
                    </option>
                  ))}
                  <option value="new">{t.logistics.newAddressOption}</option>
                </select>
              </div>

              {selectedAddressId === 'new' && (
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <div>
                    <label className="mb-1 block font-semibold text-slate-600">
                      {t.logistics.addressLabelField}
                    </label>
                    <input
                      type="text"
                      required
                      value={addrLabel}
                      onChange={(e) => setAddrLabel(e.target.value)}
                      className="mm-input bg-white"
                    />
                  </div>
                  <div>
                    <label className="mb-1 block font-semibold text-slate-600">
                      {t.logistics.postalCodeLabel}
                    </label>
                    <input
                      type="text"
                      required
                      maxLength={6}
                      pattern="^[1-9][0-9]{5}$"
                      placeholder="411037"
                      value={postalCode}
                      onChange={(e) => setPostalCode(e.target.value)}
                      className="mm-input bg-white"
                    />
                  </div>
                  <div>
                    <label className="mb-1 block font-semibold text-slate-600">
                      {t.logistics.recipientNameLabel}
                    </label>
                    <input
                      type="text"
                      required
                      value={recipientName}
                      onChange={(e) => setRecipientName(e.target.value)}
                      className="mm-input bg-white"
                    />
                  </div>
                  <div>
                    <label className="mb-1 block font-semibold text-slate-600">
                      {t.logistics.recipientPhoneLabel}
                    </label>
                    <input
                      type="tel"
                      required
                      value={recipientPhone}
                      onChange={(e) => setRecipientPhone(e.target.value)}
                      className="mm-input bg-white"
                    />
                  </div>
                  <div className="sm:col-span-2">
                    <label className="mb-1 block font-semibold text-slate-600">
                      {t.logistics.addressLineLabel}
                    </label>
                    <input
                      type="text"
                      required
                      value={addressLine}
                      onChange={(e) => setAddressLine(e.target.value)}
                      className="mm-input bg-white"
                    />
                  </div>
                  <div>
                    <label className="mb-1 block font-semibold text-slate-600">
                      {t.logistics.cityLabel}
                    </label>
                    <input
                      type="text"
                      required
                      value={city}
                      onChange={(e) => setCity(e.target.value)}
                      className="mm-input bg-white"
                    />
                  </div>
                  <div>
                    <label className="mb-1 block font-semibold text-slate-600">
                      {t.orders.districtLabel}
                    </label>
                    <input
                      type="text"
                      required
                      value={district}
                      onChange={(e) => setDistrict(e.target.value)}
                      className="mm-input bg-white"
                    />
                  </div>
                  <div>
                    <label className="mb-1 block font-semibold text-slate-600">
                      {t.orders.stateLabel}
                    </label>
                    <input
                      type="text"
                      required
                      value={stateName}
                      onChange={(e) => setStateName(e.target.value)}
                      className="mm-input bg-white"
                    />
                  </div>
                  <div>
                    <label className="mb-1 block font-semibold text-slate-600">
                      {t.logistics.localityLabel}
                    </label>
                    <input
                      type="text"
                      value={locality}
                      onChange={(e) => setLocality(e.target.value)}
                      className="mm-input bg-white"
                    />
                  </div>
                  <label className="sm:col-span-2 inline-flex items-center gap-2 font-semibold text-slate-700">
                    <input
                      type="checkbox"
                      checked={saveToBook}
                      onChange={(e) => setSaveToBook(e.target.checked)}
                    />
                    <span>{t.logistics.saveAddressLabel}</span>
                  </label>
                </div>
              )}
            </div>
          )}

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <label className="mb-1 block font-semibold text-slate-600">
                {t.logistics.scheduledPickupLabel}
              </label>
              <input
                type="datetime-local"
                value={scheduledPickup}
                onChange={(e) => setScheduledPickup(e.target.value)}
                className="mm-input"
              />
            </div>
            <div>
              <label className="mb-1 block font-semibold text-slate-600">
                {t.logistics.instructionsLabel}
              </label>
              <input
                type="text"
                maxLength={500}
                value={instructions}
                onChange={(e) => setInstructions(e.target.value)}
                className="mm-input"
              />
            </div>
          </div>

          <button type="submit" disabled={submitting} className="mm-btn-primary text-xs">
            {submitting ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <PlusCircle className="h-4 w-4" />
            )}
            <span>{submitting ? t.logistics.creatingDeliveryBtn : t.logistics.createDeliveryBtn}</span>
          </button>
        </form>
      ) : existingDelivery ? (
        <div className="flex items-center justify-between rounded-xl bg-offwhite p-3.5 text-xs">
          <div className="flex items-center gap-2">
            <MapPin className="h-4 w-4 text-forest" />
            <span className="font-bold text-forest-900">{existingDelivery.delivery_reference}</span>
          </div>
          <Link to={detailPath} className="mm-btn-secondary text-xs">
            {t.logistics.viewDeliveryBtn}
          </Link>
        </div>
      ) : (
        <p className="text-xs text-slate-500">
          {role === 'farmer' ? t.logistics.emptyFarmer : t.logistics.emptyBuyer}
        </p>
      )}
    </div>
  );
};
