import React, { useCallback, useEffect, useRef, useState } from 'react';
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
  Upload,
  X,
} from 'lucide-react';
import { ApiError } from '../../api/client';
import {
  CropListing,
  deleteCrop,
  getMyCrops,
  updateCrop,
  updateCropStatus,
  uploadCropImage,
} from '../../api/crops';
import { DashboardLayout } from '../../components/layout/DashboardLayout';
import { CropImage, resolveCropMediaUrl } from '../../components/ui/CropImage';
import { DataTable, TableColumn } from '../../components/ui/DataTable';
import { EmptyState } from '../../components/ui/EmptyState';
import { FilterPanel } from '../../components/ui/FilterPanel';
import { Modal } from '../../components/ui/Modal';
import { PageHeader } from '../../components/ui/PageHeader';
import { SearchBar } from '../../components/ui/SearchBar';
import { useLanguage } from '../../context/LanguageContext';
import { useToast } from '../../context/ToastContext';
import { ROUTES } from '../../routes/routeConfig';
import { CropQualityGrade, CropUnit } from '../../types';
import { formatINR, formatStatusLabel, getStatusBadgeStyle } from '../../utils/formatters';

const LOCKED_STATUSES = new Set(['in_pool', 'reserved', 'sold', 'archived']);

export const FarmerCropsPage: React.FC = () => {
  const { t, language } = useLanguage();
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
  const [editImageUrls, setEditImageUrls] = useState<string[]>([]);
  const [uploadingEditImage, setUploadingEditImage] = useState(false);
  const editFileInputRef = useRef<HTMLInputElement | null>(null);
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
      setError(err instanceof ApiError ? err.message : t.crops.loadError);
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
    setEditImageUrls(crop.image_urls ?? []);
  };

  const handleEditFileSelected = async (event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    event.target.value = '';
    if (!file) return;

    const allowed = ['image/jpeg', 'image/png', 'image/webp'];
    if (!allowed.includes(file.type)) {
      showToast({
        type: 'error',
        title: 'Unsupported Image',
        description: 'Please choose a JPEG, PNG, or WebP image.',
      });
      return;
    }
    if (file.size > 5 * 1024 * 1024) {
      showToast({
        type: 'error',
        title: 'Image Too Large',
        description: 'Image file must be 5 MB or smaller.',
      });
      return;
    }
    if (editImageUrls.length >= 5) {
      showToast({
        type: 'error',
        title: 'Limit Reached',
        description: t.crops.maxPhotosError,
      });
      return;
    }

    setUploadingEditImage(true);
    try {
      const uploaded = await uploadCropImage(file);
      setEditImageUrls((prev) => [uploaded.url, ...prev.filter((u) => u !== uploaded.url)].slice(0, 5));
      showToast({ type: 'success', title: 'Crop photo uploaded' });
    } catch (err) {
      showToast({
        type: 'error',
        title: 'Upload Failed',
        description: err instanceof ApiError ? err.message : 'Could not upload crop photo.',
      });
    } finally {
      setUploadingEditImage(false);
    }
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
        image_urls: editImageUrls,
        description: editForm.description.trim() || null,
      });
      showToast({
        type: 'success',
        title: 'Crop Listing Updated',
        description: `${editForm.crop_name} changes saved.`,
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
        description: `${crop.crop_name} → ${formatStatusLabel(nextStatus, language)}`,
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
      header: t.crops.colCrop,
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
      header: t.crops.quantityLabel,
      render: (row) => `${Number(row.quantity)} ${row.unit}`,
    },
    {
      key: 'price',
      header: t.crops.colAskingRate,
      align: 'right',
      render: (row) => (
        <span className="font-bold text-forest">
          {formatINR(Number(row.min_price_per_unit), language)}/{row.unit}
        </span>
      ),
    },
    {
      key: 'location',
      header: t.crops.districtLabel,
      render: (row) => `${row.district}, ${row.state}`,
    },
    {
      key: 'status',
      header: t.crops.colStatus,
      render: (row) => (
        <span
          className={`inline-flex rounded-full border px-2.5 py-0.5 text-xs font-bold ${getStatusBadgeStyle(row.status)}`}
        >
          {formatStatusLabel(row.status, language)}
        </span>
      ),
    },
    {
      key: 'actions',
      header: t.crops.colActions,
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
              <span>{t.crops.viewBtn}</span>
            </button>

            {!isLocked && (
              <button
                type="button"
                onClick={() => openEditModal(row)}
                title="Edit listing"
                className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs font-bold text-slate-700 hover:bg-slate-50"
              >
                <Edit3 className="h-3.5 w-3.5" />
                <span>{t.crops.editBtn}</span>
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
                <span>{t.crops.publishBtn}</span>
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
                <span>{t.crops.archiveBtn}</span>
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
                  <span>{t.crops.restoreDraftBtn}</span>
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
                  {t.crops.lockedArchiveLabel}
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
        title={t.crops.myCropsTitle}
        subtitle={t.crops.myCropsSubtitle}
        actions={
          <Link to={ROUTES.FARMER.ADD_CROP} className="mm-btn-primary">
            <PlusCircle className="h-4 w-4" />
            <span>{t.crops.addNewBtn}</span>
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
          placeholder={t.crops.searchPlaceholder}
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
              label: t.crops.categoryLabel,
              value: category,
              onChange: (val) => {
                setCategory(val);
                setPage(1);
              },
              options: [
                { label: t.crops.allCategories, value: 'all' },
                { label: t.crops.catVegetables, value: 'Vegetables' },
                { label: t.crops.catGrains, value: 'Grains' },
                { label: t.crops.catPulses, value: 'Pulses' },
                { label: t.crops.catFruits, value: 'Fruits' },
                { label: t.crops.catOilseeds, value: 'Oilseeds' },
                { label: t.crops.catSpices, value: 'Spices' },
                { label: t.crops.catCashCrops, value: 'Cash Crops' },
              ],
            },
            {
              key: 'status',
              label: t.crops.colStatus,
              value: statusFilter,
              onChange: (val) => {
                setStatusFilter(val);
                setPage(1);
              },
              options: [
                { label: t.crops.allStatuses, value: 'all' },
                { label: formatStatusLabel('active', language), value: 'active' },
                { label: formatStatusLabel('draft', language), value: 'draft' },
                { label: formatStatusLabel('in_pool', language), value: 'in_pool' },
                { label: formatStatusLabel('reserved', language), value: 'reserved' },
                { label: formatStatusLabel('sold', language), value: 'sold' },
                { label: formatStatusLabel('archived', language), value: 'archived' },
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
              <span>{t.common.retry}</span>
            </button>
          </div>
        ) : !loading && items.length === 0 ? (
          <EmptyState
            title={t.crops.emptyTitle}
            description={t.crops.emptyDesc}
            action={
              <Link to={ROUTES.FARMER.ADD_CROP} className="mm-btn-primary">
                <PlusCircle className="h-4 w-4" />
                <span>{t.crops.addPageTitle}</span>
              </Link>
            }
          />
        ) : (
          <>
            <DataTable
              title={t.crops.inventoryTitle}
              isLoading={loading}
              columns={columns}
              data={items}
              rowKey={(row) => row.id}
              emptyTitle={t.crops.emptyTitle}
              emptyDescription={t.crops.emptyDesc}
              mobileScrollHint={t.crops.swipeTableHint}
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
        subtitle={inspectCrop ? `${inspectCrop.category} • ${formatStatusLabel(inspectCrop.status, language)}` : ''}
        footer={
          <button type="button" onClick={() => setInspectCrop(null)} className="mm-btn-secondary">
            {t.common.close}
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
                  {formatINR(Number(inspectCrop.min_price_per_unit), language)}/{inspectCrop.unit}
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
        subtitle="Changes are validated and saved immediately"
        maxWidthClass="max-w-2xl"
      >
        <form onSubmit={handleSaveEdit} className="space-y-4">
          <div className="flex flex-col gap-3 rounded-2xl border border-forest-100 bg-offwhite p-3 sm:flex-row sm:items-center">
            <CropImage
              src={editImageUrls[0]}
              alt={editForm.crop_name.trim() || editForm.category || t.marketplace.noImageFallback}
              cropName={editForm.crop_name}
              category={editForm.category}
              className="h-28 w-full shrink-0 rounded-xl border border-forest-100 sm:w-40"
            />
            <div className="min-w-0 flex-1 space-y-1.5">
              <p className="text-[11px] font-bold uppercase tracking-wide text-forest-800">
                {t.crops.previewTitle}
              </p>
              <p className="truncate text-sm font-extrabold text-forest-900">
                {editForm.crop_name.trim() || editForm.category}
                {editForm.variety.trim() ? ` (${editForm.variety.trim()})` : ''}
              </p>
              <p className="text-xs text-slate-600">
                {editImageUrls.length
                  ? t.crops.previewUploadedNote
                  : t.crops.previewIllustrativeNote}
              </p>
              <div className="flex flex-wrap items-center gap-2 pt-1">
                <input
                  ref={editFileInputRef}
                  type="file"
                  accept="image/jpeg,image/png,image/webp"
                  onChange={(e) => void handleEditFileSelected(e)}
                  className="hidden"
                />
                <button
                  type="button"
                  disabled={uploadingEditImage}
                  onClick={() => editFileInputRef.current?.click()}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-forest-200 bg-white px-2.5 py-1 text-xs font-bold text-forest hover:bg-forest-50"
                >
                  {uploadingEditImage ? (
                    <>
                      <Loader2 className="h-3.5 w-3.5 animate-spin" />
                      <span>{t.crops.uploadingPhoto}</span>
                    </>
                  ) : (
                    <>
                      <Upload className="h-3.5 w-3.5" />
                      <span>{editImageUrls.length > 0 ? t.crops.replacePhoto : t.crops.uploadPhotoBtn}</span>
                    </>
                  )}
                </button>
                {editImageUrls.length > 0 && (
                  <button
                    type="button"
                    onClick={() => setEditImageUrls([])}
                    className="inline-flex items-center gap-1 rounded-lg border border-red-200 bg-white px-2.5 py-1 text-xs font-bold text-red-700 hover:bg-red-50"
                  >
                    <X className="h-3.5 w-3.5" />
                    <span>{t.crops.removePhoto}</span>
                  </button>
                )}
              </div>
              {editImageUrls.length > 1 && (
                <div className="flex flex-wrap gap-1.5 pt-1">
                  {editImageUrls.map((url, idx) => (
                    <div
                      key={`${url}-${idx}`}
                      className="flex items-center gap-1 rounded-lg border border-forest-200 bg-white p-1 text-[10px]"
                    >
                      <img
                        src={resolveCropMediaUrl(url)}
                        alt={`Photo ${idx + 1}`}
                        className="h-6 w-6 rounded object-cover"
                      />
                      <button
                        type="button"
                        onClick={() => setEditImageUrls((prev) => prev.filter((_, i) => i !== idx))}
                        aria-label={t.crops.removePhoto}
                        className="text-slate-500 hover:text-red-600"
                      >
                        <X className="h-3 w-3" />
                      </button>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>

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
                <option value="Vegetables">{t.crops.catVegetables}</option>
                <option value="Grains">{t.crops.catGrains}</option>
                <option value="Pulses">{t.crops.catPulses}</option>
                <option value="Fruits">{t.crops.catFruits}</option>
                <option value="Oilseeds">{t.crops.catOilseeds}</option>
                <option value="Spices">{t.crops.catSpices}</option>
                <option value="Cash Crops">{t.crops.catCashCrops}</option>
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
              <label className="mb-1 block text-xs font-bold text-slate-700">{t.crops.gradeLabel} *</label>
              <select
                value={editForm.quality_grade}
                onChange={(e) =>
                  setEditForm({ ...editForm, quality_grade: e.target.value as CropQualityGrade })
                }
                className="mm-input"
              >
                <option value="A">{t.crops.gradeA}</option>
                <option value="B">{t.crops.gradeB}</option>
                <option value="C">{t.crops.gradeC}</option>
                <option value="organic">{t.crops.gradeOrganic}</option>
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
            <label className="mb-1 block text-xs font-bold text-slate-700">{t.crops.descriptionLabel}</label>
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
              {t.common.cancel}
            </button>
            <button type="submit" disabled={savingEdit} className="mm-btn-primary">
              {savingEdit ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  <span>{t.common.saving}</span>
                </>
              ) : (
                <span>{t.crops.saveChanges}</span>
              )}
            </button>
          </div>
        </form>
      </Modal>

      {/* Delete Confirmation Modal */}
      <Modal
        isOpen={Boolean(deletingCrop)}
        onClose={() => setDeletingCrop(null)}
        title={t.crops.deleteModalTitle}
        subtitle={t.crops.deleteModalSubtitle}
        footer={
          <>
            <button
              type="button"
              onClick={() => setDeletingCrop(null)}
              className="mm-btn-secondary"
            >
              {t.common.cancel}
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
                  <span>{t.crops.deletingLabel}</span>
                </>
              ) : (
                <span>{t.crops.confirmDeleteBtn}</span>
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
