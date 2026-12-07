import React, { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  AlertCircle,
  Archive,
  CheckCircle2,
  Edit3,
  Eye,
  Loader2,
  PlusCircle,
  RefreshCw,
  Trash2,
} from 'lucide-react';
import { ApiError } from '../../api/client';
import {
  CropListing,
  deleteCrop,
  getMyCrops,
  updateCrop,
  updateCropStatus,
} from '../../api/crops';
import { DashboardLayout } from '../../components/layout/DashboardLayout';
import { DataTable, TableColumn } from '../../components/ui/DataTable';
import { EmptyState } from '../../components/ui/EmptyState';
import { FilterPanel } from '../../components/ui/FilterPanel';
import { Modal } from '../../components/ui/Modal';
import { PageHeader } from '../../components/ui/PageHeader';
import { SearchBar } from '../../components/ui/SearchBar';
import { useToast } from '../../context/ToastContext';
import { ROUTES } from '../../routes/routeConfig';
import { CropQualityGrade, CropUnit } from '../../types';
import { formatINR, formatStatusLabel, getStatusBadgeStyle } from '../../utils/formatters';

const LOCKED_STATUSES = new Set(['in_pool', 'reserved', 'sold', 'archived']);

export const FarmerCropsPage: React.FC = () => {
  const { showToast } = useToast();

  const [items, setItems] = useState<CropListing[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);
  const [search, setSearch] = useState('');
  const [category, setCategory] = useState('all');
  const [statusFilter, setStatusFilter] = useState('all');

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [inspectCrop, setInspectCrop] = useState<CropListing | null>(null);
  const [editingCrop, setEditingCrop] = useState<CropListing | null>(null);
  const [deletingCrop, setDeletingCrop] = useState<CropListing | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);

  // Edit modal form state
  const [editForm, setEditForm] = useState({
    crop_name: '',
    category: 'Vegetables',
    variety: '',
    quantity: '',
    unit: 'quintal' as CropUnit,
    min_price_per_unit: '',
    quality_grade: 'A' as CropQualityGrade,
    harvest_date: '',
    available_until: '',
    state: '',
    district: '',
    description: '',
  });
  const [savingEdit, setSavingEdit] = useState(false);

  const fetchCrops = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await getMyCrops({
        q: search,
        category,
        status: statusFilter,
        page,
        page_size: 10,
      });
      setItems(res.items);
      setTotal(res.total);
      setTotalPages(res.total_pages);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to fetch your crop listings.');
    } finally {
      setLoading(false);
    }
  }, [search, category, statusFilter, page]);

  useEffect(() => {
    void fetchCrops();
  }, [fetchCrops]);

  const openEditModal = (crop: CropListing) => {
    setEditingCrop(crop);
    setEditForm({
      crop_name: crop.crop_name,
      category: crop.category,
      variety: crop.variety ?? '',
      quantity: String(Number(crop.quantity)),
      unit: crop.unit,
      min_price_per_unit: String(Number(crop.min_price_per_unit)),
      quality_grade: crop.quality_grade,
      harvest_date: crop.harvest_date,
      available_until: crop.available_until ?? '',
      state: crop.state,
      district: crop.district,
      description: crop.description ?? '',
    });
  };

  const handleSaveEdit = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!editingCrop) return;

    if (
      !editForm.crop_name.trim() ||
      Number(editForm.quantity) <= 0 ||
      Number(editForm.min_price_per_unit) <= 0 ||
      !editForm.harvest_date ||
      !editForm.district.trim()
    ) {
      showToast({
        type: 'error',
        title: 'Validation Error',
        description: 'Please provide valid crop name, positive quantity/price, date, and district.',
      });
      return;
    }

    setSavingEdit(true);
    try {
      await updateCrop(editingCrop.id, {
        crop_name: editForm.crop_name.trim(),
        category: editForm.category,
        variety: editForm.variety.trim() || null,
        quantity: Number(editForm.quantity),
        unit: editForm.unit,
        min_price_per_unit: Number(editForm.min_price_per_unit),
        quality_grade: editForm.quality_grade,
        harvest_date: editForm.harvest_date,
        available_until: editForm.available_until || null,
        state: editForm.state.trim(),
        district: editForm.district.trim(),
        latitude: editingCrop.latitude ? Number(editingCrop.latitude) : null,
        longitude: editingCrop.longitude ? Number(editingCrop.longitude) : null,
        image_urls: editingCrop.image_urls,
        description: editForm.description.trim() || null,
      });
      showToast({
        type: 'success',
        title: 'Crop Listing Updated',
        description: `${editForm.crop_name} changes saved to PostgreSQL.`,
      });
      setEditingCrop(null);
      await fetchCrops();
    } catch (err) {
      showToast({
        type: 'error',
        title: 'Update Failed',
        description: err instanceof ApiError ? err.message : 'Unable to update listing.',
      });
    } finally {
      setSavingEdit(false);
    }
  };

  const handleStatusChange = async (
    crop: CropListing,
    nextStatus: 'draft' | 'active' | 'archived'
  ) => {
    setBusyId(crop.id);
    try {
      await updateCropStatus(crop.id, nextStatus);
      showToast({
        type: 'success',
        title: 'Listing Status Updated',
        description: `${crop.crop_name} is now ${formatStatusLabel(nextStatus)}.`,
      });
      await fetchCrops();
    } catch (err) {
      showToast({
        type: 'error',
        title: 'Status Update Failed',
        description: err instanceof ApiError ? err.message : 'Could not change status.',
      });
    } finally {
      setBusyId(null);
    }
  };

  const handleConfirmDelete = async () => {
    if (!deletingCrop) return;
    setBusyId(deletingCrop.id);
    try {
      const res = await deleteCrop(deletingCrop.id);
      showToast({
        type: 'success',
        title: 'Listing Removed',
        description: res.message,
      });
      setDeletingCrop(null);
      await fetchCrops();
    } catch (err) {
      showToast({
        type: 'error',
        title: 'Cannot Delete Listing',
        description: err instanceof ApiError ? err.message : 'Delete operation failed.',
      });
    } finally {
      setBusyId(null);
    }
  };

  const columns: TableColumn<CropListing>[] = [
    {
      key: 'crop',
      header: 'Crop & Variety',
      render: (row) => (
        <div>
          <p className="font-bold text-forest-900">{row.crop_name}</p>
          <p className="text-xs text-slate-500">
            {row.variety || row.category} • Grade {row.quality_grade.toUpperCase()}
          </p>
        </div>
      ),
    },
    {
      key: 'qty',
      header: 'Quantity',
      render: (row) => `${Number(row.quantity)} ${row.unit}`,
    },
    {
      key: 'price',
      header: 'Min Price',
      align: 'right',
      render: (row) => (
        <span className="font-bold text-forest">
          {formatINR(Number(row.min_price_per_unit))}/{row.unit}
        </span>
      ),
    },
    {
      key: 'location',
      header: 'District',
      render: (row) => `${row.district}, ${row.state}`,
    },
    {
      key: 'status',
      header: 'Status',
      render: (row) => (
        <span
          className={`inline-flex rounded-full border px-2.5 py-0.5 text-xs font-bold ${getStatusBadgeStyle(row.status)}`}
        >
          {formatStatusLabel(row.status)}
        </span>
      ),
    },
    {
      key: 'actions',
      header: 'Actions',
      align: 'right',
      render: (row) => {
        const isLocked = LOCKED_STATUSES.has(row.status);
        const isBusy = busyId === row.id;
        return (
          <div className="inline-flex items-center gap-1.5">
            <button
              type="button"
              onClick={() => setInspectCrop(row)}
              title="Inspect details"
              className="inline-flex items-center gap-1 rounded-lg border border-forest-200 px-2.5 py-1.5 text-xs font-bold text-forest hover:bg-forest-50"
            >
              <Eye className="h-3.5 w-3.5" />
              <span>View</span>
            </button>

            {!isLocked && (
              <button
                type="button"
                onClick={() => openEditModal(row)}
                title="Edit listing"
                className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs font-bold text-slate-700 hover:bg-slate-50"
              >
                <Edit3 className="h-3.5 w-3.5" />
                <span>Edit</span>
              </button>
            )}

            {row.status === 'draft' && (
              <button
                type="button"
                disabled={isBusy}
                onClick={() => void handleStatusChange(row, 'active')}
                className="inline-flex items-center gap-1 rounded-lg bg-leaf px-2.5 py-1.5 text-xs font-bold text-white hover:bg-leaf-600 disabled:opacity-50"
              >
                <CheckCircle2 className="h-3.5 w-3.5" />
                <span>Publish</span>
              </button>
            )}

            {row.status === 'active' && (
              <button
                type="button"
                disabled={isBusy}
                onClick={() => void handleStatusChange(row, 'archived')}
                title="Archive listing"
                className="inline-flex items-center gap-1 rounded-lg border border-gold-300 bg-gold-50 px-2.5 py-1.5 text-xs font-bold text-gold-700 hover:bg-gold-100 disabled:opacity-50"
              >
                <Archive className="h-3.5 w-3.5" />
                <span>Archive</span>
              </button>
            )}

            {row.status === 'archived' &&
              row.archive_reason !== 'historical_records' &&
              row.archive_reason !== 'admin_moderation' &&
              Number(row.quantity) > 0 && (
                <button
                  type="button"
                  disabled={isBusy}
                  onClick={() => void handleStatusChange(row, 'draft')}
                  className="inline-flex items-center gap-1 rounded-lg border border-forest-200 px-2.5 py-1.5 text-xs font-bold text-forest hover:bg-forest-50 disabled:opacity-50"
                >
                  <span>Restore Draft</span>
                </button>
              )}

            {row.status === 'archived' &&
              (row.archive_reason === 'historical_records' ||
                row.archive_reason === 'admin_moderation' ||
                Number(row.quantity) <= 0) && (
                <span
                  title="Locked archive due to historical records, moderation, or depleted quantity"
                  className="inline-flex items-center rounded-lg border border-slate-200 bg-slate-50 px-2 py-1 text-[11px] font-semibold text-slate-500"
                >
                  Locked Archive
                </span>
              )}

            <button
              type="button"
              disabled={isBusy}
              onClick={() => setDeletingCrop(row)}
              title="Delete listing"
              className="inline-flex items-center gap-1 rounded-lg border border-red-200 bg-red-50 px-2.5 py-1.5 text-xs font-bold text-red-700 hover:bg-red-100 disabled:opacity-50"
            >
              <Trash2 className="h-3.5 w-3.5" />
            </button>
          </div>
        );
      },
    },
  ];

  return (
    <DashboardLayout role="farmer">
      <PageHeader
        title="My Crop Listings"
        subtitle="Create, edit, publish, archive, and manage your produce inventory stored in PostgreSQL."
        actions={
          <Link to={ROUTES.FARMER.ADD_CROP} className="mm-btn-primary">
            <PlusCircle className="h-4 w-4" />
            <span>Add New Crop</span>
          </Link>
        }
      />

      <div className="space-y-4">
        <SearchBar
          value={search}
          onChange={(val) => {
            setSearch(val);
            setPage(1);
          }}
          placeholder="Search crop, variety, or district..."
        />

        <FilterPanel
          resultCount={total}
          onReset={() => {
            setSearch('');
            setCategory('all');
            setStatusFilter('all');
            setPage(1);
          }}
          fields={[
            {
              key: 'category',
              label: 'Category',
              value: category,
              onChange: (val) => {
                setCategory(val);
                setPage(1);
              },
              options: [
                { label: 'All Categories', value: 'all' },
                { label: 'Vegetables', value: 'Vegetables' },
                { label: 'Grains', value: 'Grains' },
                { label: 'Pulses', value: 'Pulses' },
                { label: 'Fruits', value: 'Fruits' },
                { label: 'Oilseeds', value: 'Oilseeds' },
                { label: 'Spices', value: 'Spices' },
                { label: 'Cash Crops', value: 'Cash Crops' },
              ],
            },
            {
              key: 'status',
              label: 'Status',
              value: statusFilter,
              onChange: (val) => {
                setStatusFilter(val);
                setPage(1);
              },
              options: [
                { label: 'All Statuses', value: 'all' },
                { label: 'Active', value: 'active' },
                { label: 'Draft', value: 'draft' },
                { label: 'In Pool', value: 'in_pool' },
                { label: 'Reserved', value: 'reserved' },
                { label: 'Sold', value: 'sold' },
                { label: 'Archived', value: 'archived' },
              ],
            },
          ]}
        />

        {error ? (
          <div className="mm-card flex flex-col items-center justify-center p-8 text-center">
            <AlertCircle className="h-8 w-8 text-red-600" />
            <p className="mt-3 text-sm font-bold text-slate-900">{error}</p>
            <button type="button" onClick={() => void fetchCrops()} className="mm-btn-primary mt-4">
              <RefreshCw className="h-4 w-4" />
              <span>Retry</span>
            </button>
          </div>
        ) : !loading && items.length === 0 ? (
          <EmptyState
            title="No crop listings found"
            description="Add a new crop listing or clear your active search and status filters."
            action={
              <Link to={ROUTES.FARMER.ADD_CROP} className="mm-btn-primary">
                <PlusCircle className="h-4 w-4" />
                <span>Add Crop Listing</span>
              </Link>
            }
          />
        ) : (
          <>
            <DataTable
              title="Your Harvest Inventory"
              isLoading={loading}
              columns={columns}
              data={items}
              rowKey={(row) => row.id}
            />

            {totalPages > 1 && (
              <div className="flex items-center justify-between rounded-2xl border border-forest-100 bg-white px-4 py-3 text-xs font-semibold text-slate-600">
                <span>
                  Page {page} of {totalPages} ({total} listings)
                </span>
                <div className="flex gap-2">
                  <button
                    type="button"
                    disabled={page <= 1}
                    onClick={() => setPage((p) => Math.max(1, p - 1))}
                    className="rounded-lg border border-forest-200 px-3 py-1.5 font-bold text-forest disabled:opacity-40"
                  >
                    Previous
                  </button>
                  <button
                    type="button"
                    disabled={page >= totalPages}
                    onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                    className="rounded-lg border border-forest-200 px-3 py-1.5 font-bold text-forest disabled:opacity-40"
                  >
                    Next
                  </button>
                </div>
              </div>
            )}
          </>
        )}
      </div>

      {/* Inspect Modal */}
      <Modal
        isOpen={Boolean(inspectCrop)}
        onClose={() => setInspectCrop(null)}
        title={
          inspectCrop
            ? `${inspectCrop.crop_name}${inspectCrop.variety ? ` (${inspectCrop.variety})` : ''}`
            : 'Crop Details'
        }
        subtitle={inspectCrop ? `${inspectCrop.category} • ${formatStatusLabel(inspectCrop.status)}` : ''}
        footer={
          <button type="button" onClick={() => setInspectCrop(null)} className="mm-btn-secondary">
            Close
          </button>
        }
      >
        {inspectCrop && (
          <div className="space-y-4 text-sm">
            {inspectCrop.description && <p className="text-slate-700">{inspectCrop.description}</p>}
            <div className="grid grid-cols-2 gap-3 rounded-xl bg-offwhite p-4 text-xs">
              <div>
                <p className="text-slate-500">Available / Initial Qty</p>
                <p className="font-bold text-forest-900">
                  {Number(inspectCrop.quantity)} / {Number(inspectCrop.initial_quantity)}{' '}
                  {inspectCrop.unit}
                </p>
              </div>
              <div>
                <p className="text-slate-500">Min Ask Price</p>
                <p className="font-bold text-forest">
                  {formatINR(Number(inspectCrop.min_price_per_unit))}/{inspectCrop.unit}
                </p>
              </div>
              <div>
                <p className="text-slate-500">Harvest Date</p>
                <p className="font-semibold">{inspectCrop.harvest_date}</p>
              </div>
              <div>
                <p className="text-slate-500">Available Until</p>
                <p className="font-semibold">{inspectCrop.available_until ?? 'Not specified'}</p>
              </div>
              <div>
                <p className="text-slate-500">Location</p>
                <p className="font-semibold">
                  {inspectCrop.district}, {inspectCrop.state}
                </p>
              </div>
              <div>
                <p className="text-slate-500">Coordinates</p>
                <p className="font-semibold">
                  {inspectCrop.latitude && inspectCrop.longitude
                    ? `${inspectCrop.latitude}, ${inspectCrop.longitude}`
                    : 'Not pinned'}
                </p>
              </div>
            </div>
            {inspectCrop.image_urls.length > 0 && (
              <div>
                <p className="mb-2 text-xs font-bold text-slate-600">Attached Image URLs</p>
                <div className="space-y-1 text-xs text-forest">
                  {inspectCrop.image_urls.map((url) => (
                    <a
                      key={url}
                      href={url}
                      target="_blank"
                      rel="noreferrer"
                      className="block truncate underline"
                    >
                      {url}
                    </a>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}
      </Modal>

      {/* Edit Modal */}
      <Modal
        isOpen={Boolean(editingCrop)}
        onClose={() => setEditingCrop(null)}
        title={`Edit ${editingCrop?.crop_name ?? 'Crop Listing'}`}
        subtitle="Changes are validated and persisted to PostgreSQL"
        maxWidthClass="max-w-2xl"
      >
        <form onSubmit={handleSaveEdit} className="space-y-4">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <div>
              <label className="mb-1 block text-xs font-bold text-slate-700">Crop Name *</label>
              <input
                type="text"
                value={editForm.crop_name}
                onChange={(e) => setEditForm({ ...editForm, crop_name: e.target.value })}
                className="mm-input"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-bold text-slate-700">Category *</label>
              <select
                value={editForm.category}
                onChange={(e) => setEditForm({ ...editForm, category: e.target.value })}
                className="mm-input"
              >
                <option value="Vegetables">Vegetables</option>
                <option value="Grains">Grains</option>
                <option value="Pulses">Pulses</option>
                <option value="Fruits">Fruits</option>
                <option value="Oilseeds">Oilseeds</option>
                <option value="Spices">Spices</option>
                <option value="Cash Crops">Cash Crops</option>
              </select>
            </div>
            <div>
              <label className="mb-1 block text-xs font-bold text-slate-700">Variety</label>
              <input
                type="text"
                value={editForm.variety}
                onChange={(e) => setEditForm({ ...editForm, variety: e.target.value })}
                className="mm-input"
              />
            </div>
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-4">
            <div>
              <label className="mb-1 block text-xs font-bold text-slate-700">Quantity *</label>
              <input
                type="number"
                step="0.001"
                min="0.001"
                value={editForm.quantity}
                onChange={(e) => setEditForm({ ...editForm, quantity: e.target.value })}
                className="mm-input"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-bold text-slate-700">Unit *</label>
              <select
                value={editForm.unit}
                onChange={(e) => setEditForm({ ...editForm, unit: e.target.value as CropUnit })}
                className="mm-input"
              >
                <option value="quintal">Quintal</option>
                <option value="kg">Kilogram (kg)</option>
                <option value="ton">Metric Ton</option>
              </select>
            </div>
            <div>
              <label className="mb-1 block text-xs font-bold text-slate-700">Min Price *</label>
              <input
                type="number"
                step="0.01"
                min="1"
                value={editForm.min_price_per_unit}
                onChange={(e) => setEditForm({ ...editForm, min_price_per_unit: e.target.value })}
                className="mm-input"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-bold text-slate-700">Grade *</label>
              <select
                value={editForm.quality_grade}
                onChange={(e) =>
                  setEditForm({ ...editForm, quality_grade: e.target.value as CropQualityGrade })
                }
                className="mm-input"
              >
                <option value="A">Grade A</option>
                <option value="B">Grade B</option>
                <option value="C">Grade C</option>
                <option value="organic">Organic</option>
              </select>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs font-bold text-slate-700">Harvest Date *</label>
              <input
                type="date"
                value={editForm.harvest_date}
                onChange={(e) => setEditForm({ ...editForm, harvest_date: e.target.value })}
                className="mm-input"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-bold text-slate-700">Available Until</label>
              <input
                type="date"
                value={editForm.available_until}
                onChange={(e) => setEditForm({ ...editForm, available_until: e.target.value })}
                className="mm-input"
              />
            </div>
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs font-bold text-slate-700">State *</label>
              <input
                type="text"
                value={editForm.state}
                onChange={(e) => setEditForm({ ...editForm, state: e.target.value })}
                className="mm-input"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-bold text-slate-700">District *</label>
              <input
                type="text"
                value={editForm.district}
                onChange={(e) => setEditForm({ ...editForm, district: e.target.value })}
                className="mm-input"
              />
            </div>
          </div>

          <div>
            <label className="mb-1 block text-xs font-bold text-slate-700">Description</label>
            <textarea
              rows={2}
              value={editForm.description}
              onChange={(e) => setEditForm({ ...editForm, description: e.target.value })}
              className="mm-input"
            />
          </div>

          <div className="flex justify-end gap-2.5 border-t border-slate-100 pt-4">
            <button
              type="button"
              onClick={() => setEditingCrop(null)}
              className="mm-btn-secondary"
            >
              Cancel
            </button>
            <button type="submit" disabled={savingEdit} className="mm-btn-primary">
              {savingEdit ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  <span>Saving...</span>
                </>
              ) : (
                <span>Save Changes</span>
              )}
            </button>
          </div>
        </form>
      </Modal>

      {/* Delete Confirmation Modal */}
      <Modal
        isOpen={Boolean(deletingCrop)}
        onClose={() => setDeletingCrop(null)}
        title="Delete Crop Listing?"
        subtitle="Unreferenced listings are permanently deleted; listings with historical records are archived."
        footer={
          <>
            <button
              type="button"
              onClick={() => setDeletingCrop(null)}
              className="mm-btn-secondary"
            >
              Cancel
            </button>
            <button
              type="button"
              disabled={busyId === deletingCrop?.id}
              onClick={() => void handleConfirmDelete()}
              className="inline-flex min-h-[44px] items-center justify-center gap-2 rounded-xl bg-red-600 px-5 py-2.5 text-sm font-bold text-white transition hover:bg-red-700 disabled:opacity-60"
            >
              {busyId === deletingCrop?.id ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  <span>Deleting...</span>
                </>
              ) : (
                <span>Confirm Delete</span>
              )}
            </button>
          </>
        }
      >
        {deletingCrop && (
          <p className="text-sm text-slate-700">
            Are you sure you want to remove{' '}
            <strong>
              {deletingCrop.crop_name} ({Number(deletingCrop.quantity)} {deletingCrop.unit})
            </strong>
            ?
          </p>
        )}
      </Modal>
    </DashboardLayout>
  );
};
