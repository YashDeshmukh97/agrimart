import React, { useRef, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { AlertCircle, ArrowLeft, Crosshair, ImagePlus, Loader2, Plus, Upload, X } from 'lucide-react';
import { ApiError } from '../../api/client';
import { createCrop, uploadCropImage } from '../../api/crops';
import { DashboardLayout } from '../../components/layout/DashboardLayout';
import { CropImage, resolveCropMediaUrl } from '../../components/ui/CropImage';
import { PageHeader } from '../../components/ui/PageHeader';
import { useAuth } from '../../context/AuthContext';
import { useLanguage } from '../../context/LanguageContext';
import { useToast } from '../../context/ToastContext';
import { ROUTES } from '../../routes/routeConfig';
import { CropQualityGrade, CropUnit } from '../../types';

interface CropFormState {
  cropName: string;
  category: string;
  variety: string;
  quantity: string;
  unit: CropUnit;
  minPricePerUnit: string;
  qualityGrade: CropQualityGrade;
  harvestDate: string;
  availableUntil: string;
  status: 'active' | 'draft';
  state: string;
  district: string;
  latitude: string;
  longitude: string;
  description: string;
}

export const AddCropPage: React.FC = () => {
  const { user } = useAuth();
  const { t } = useLanguage();
  const { showToast } = useToast();
  const navigate = useNavigate();

  const [form, setForm] = useState<CropFormState>({
    cropName: '',
    category: 'Vegetables',
    variety: '',
    quantity: '',
    unit: 'quintal',
    minPricePerUnit: '',
    qualityGrade: 'A',
    harvestDate: new Date().toISOString().slice(0, 10),
    availableUntil: '',
    status: 'active',
    state: user?.state ?? 'Maharashtra',
    district: user?.district ?? '',
    latitude: '',
    longitude: '',
    description: '',
  });
  const [imageInput, setImageInput] = useState('');
  const [imageUrls, setImageUrls] = useState<string[]>([]);
  const [uploadingImage, setUploadingImage] = useState(false);
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [apiError, setApiError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [locating, setLocating] = useState(false);

  const handleUseGps = () => {
    if (!navigator.geolocation) {
      showToast({
        type: 'warning',
        title: 'Geolocation Unavailable',
        description: 'Enter latitude and longitude manually if desired.',
      });
      return;
    }

    setLocating(true);
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setForm((prev) => ({
          ...prev,
          latitude: pos.coords.latitude.toFixed(6),
          longitude: pos.coords.longitude.toFixed(6),
        }));
        setLocating(false);
      },
      () => {
        setLocating(false);
        showToast({
          type: 'warning',
          title: 'Location Permission Denied',
          description: 'Could not detect GPS coordinates automatically.',
        });
      },
      { timeout: 8000 }
    );
  };

  const handleAddImageUrl = () => {
    const trimmed = imageInput.trim();
    if (!trimmed) return;
    if (!trimmed.startsWith('https://') && !trimmed.startsWith('http://')) {
      setErrors((prev) => ({
        ...prev,
        imageInput: 'Image URL must start with http:// or https://.',
      }));
      return;
    }
    if (imageUrls.length >= 5) {
      setErrors((prev) => ({ ...prev, imageInput: 'Maximum 5 image URLs allowed.' }));
      return;
    }
    if (!imageUrls.includes(trimmed)) {
      setImageUrls((prev) => [...prev, trimmed]);
    }
    setImageInput('');
    setErrors((prev) => {
      const next = { ...prev };
      delete next.imageInput;
      return next;
    });
  };

  const handleFileSelected = async (
    event: React.ChangeEvent<HTMLInputElement>,
    replacePrimary = false
  ) => {
    const file = event.target.files?.[0];
    event.target.value = '';
    if (!file) return;

    const allowed = ['image/jpeg', 'image/png', 'image/webp'];
    if (!allowed.includes(file.type)) {
      setErrors((prev) => ({
        ...prev,
        imageInput: 'Unsupported file type. Please choose a JPEG, PNG, or WebP image.',
      }));
      return;
    }
    if (file.size > 5 * 1024 * 1024) {
      setErrors((prev) => ({
        ...prev,
        imageInput: 'Image file must be 5 MB or smaller.',
      }));
      return;
    }
    if (!replacePrimary && imageUrls.length >= 5) {
      setErrors((prev) => ({ ...prev, imageInput: t.crops.maxPhotosError }));
      return;
    }

    setUploadingImage(true);
    setErrors((prev) => {
      const next = { ...prev };
      delete next.imageInput;
      return next;
    });
    try {
      const uploaded = await uploadCropImage(file);
      setImageUrls((prev) =>
        replacePrimary && prev.length > 0 ? [uploaded.url, ...prev.slice(1)] : [...prev, uploaded.url]
      );
      showToast({ type: 'success', title: 'Crop photo uploaded' });
    } catch (err) {
      setErrors((prev) => ({
        ...prev,
        imageInput: err instanceof ApiError ? err.message : 'Failed to upload crop photo.',
      }));
    } finally {
      setUploadingImage(false);
    }
  };

  const handleSubmit = async (event: React.FormEvent) => {
    event.preventDefault();
    setApiError(null);
    const nextErrors: Record<string, string> = {};

    if (form.cropName.trim().length < 2) {
      nextErrors.cropName = 'Crop name is required (min 2 characters).';
    }
    if (!form.quantity || Number(form.quantity) <= 0) {
      nextErrors.quantity = 'Enter a valid positive quantity.';
    }
    if (!form.minPricePerUnit || Number(form.minPricePerUnit) <= 0) {
      nextErrors.minPricePerUnit = 'Enter a valid minimum price per unit.';
    }
    if (!form.harvestDate) {
      nextErrors.harvestDate = 'Harvest date is required.';
    }
    if (form.availableUntil && form.harvestDate && form.availableUntil < form.harvestDate) {
      nextErrors.availableUntil = 'Available-until date cannot be earlier than harvest date.';
    }
    if (form.state.trim().length < 2) {
      nextErrors.state = 'State is required.';
    }
    if (form.district.trim().length < 2) {
      nextErrors.district = 'District is required.';
    }

    setErrors(nextErrors);
    if (Object.keys(nextErrors).length > 0) return;

    setSubmitting(true);
    try {
      const created = await createCrop({
        crop_name: form.cropName.trim(),
        category: form.category,
        variety: form.variety.trim() || null,
        quantity: Number(form.quantity),
        unit: form.unit,
        min_price_per_unit: Number(form.minPricePerUnit),
        quality_grade: form.qualityGrade,
        harvest_date: form.harvestDate,
        available_until: form.availableUntil || null,
        description: form.description.trim() || null,
        state: form.state.trim(),
        district: form.district.trim(),
        latitude: form.latitude.trim() ? Number(form.latitude) : null,
        longitude: form.longitude.trim() ? Number(form.longitude) : null,
        image_urls: imageUrls,
        status: form.status,
      });

      showToast({
        type: 'success',
        title: 'Crop Listing Created',
        description: `${created.crop_name} (${Number(created.quantity)} ${created.unit}) saved as ${created.status}.`,
      });
      navigate(ROUTES.FARMER.CROPS, { replace: true });
    } catch (err) {
      setApiError(
        err instanceof ApiError ? err.message : 'Unable to save crop listing right now.'
      );
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <DashboardLayout role="farmer">
      <PageHeader
        title={t.crops.addPageTitle}
        subtitle={t.crops.addPageSubtitle}
        actions={
          <Link to={ROUTES.FARMER.CROPS} className="mm-btn-secondary">
            <ArrowLeft className="h-4 w-4" />
            <span>{t.common.back}</span>
          </Link>
        }
      />

      {apiError && (
        <div
          role="alert"
          className="mb-5 flex items-start gap-2.5 rounded-2xl border border-red-200 bg-red-50 p-4 text-xs font-medium text-red-700"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
          <span>{apiError}</span>
        </div>
      )}

      <form onSubmit={handleSubmit} noValidate className="mm-card space-y-5 p-6">
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
          <div>
            <label htmlFor="crop-name" className="mb-1 block text-xs font-bold text-slate-700">
              {t.crops.cropNameLabel} *
            </label>
            <input
              id="crop-name"
              type="text"
              value={form.cropName}
              onChange={(e) => setForm({ ...form, cropName: e.target.value })}
              placeholder="e.g., Onion"
              className="mm-input"
            />
            {errors.cropName && <p className="mt-1 text-xs text-red-600">{errors.cropName}</p>}
          </div>

          <div>
            <label htmlFor="crop-category" className="mb-1 block text-xs font-bold text-slate-700">
              {t.crops.categoryLabel} *
            </label>
            <select
              id="crop-category"
              value={form.category}
              onChange={(e) => setForm({ ...form, category: e.target.value })}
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
            <label htmlFor="crop-variety" className="mb-1 block text-xs font-bold text-slate-700">
              {t.crops.varietyLabel}
            </label>
            <input
              id="crop-variety"
              type="text"
              value={form.variety}
              onChange={(e) => setForm({ ...form, variety: e.target.value })}
              placeholder="e.g., Red Nashik"
              className="mm-input"
            />
          </div>
        </div>

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-4">
          <div>
            <label htmlFor="crop-qty" className="mb-1 block text-xs font-bold text-slate-700">
              {t.crops.quantityLabel} *
            </label>
            <input
              id="crop-qty"
              type="number"
              min="0.001"
              step="0.001"
              value={form.quantity}
              onChange={(e) => setForm({ ...form, quantity: e.target.value })}
              placeholder="e.g., 25"
              className="mm-input"
            />
            {errors.quantity && <p className="mt-1 text-xs text-red-600">{errors.quantity}</p>}
          </div>

          <div>
            <label htmlFor="crop-unit" className="mb-1 block text-xs font-bold text-slate-700">
              {t.crops.unitLabel} *
            </label>
            <select
              id="crop-unit"
              value={form.unit}
              onChange={(e) => setForm({ ...form, unit: e.target.value as CropUnit })}
              className="mm-input"
            >
              <option value="quintal">Quintal</option>
              <option value="kg">Kilogram (kg)</option>
              <option value="ton">Metric Ton</option>
            </select>
          </div>

          <div>
            <label htmlFor="crop-price" className="mb-1 block text-xs font-bold text-slate-700">
              {t.crops.priceLabel} *
            </label>
            <input
              id="crop-price"
              type="number"
              min="1"
              step="0.01"
              value={form.minPricePerUnit}
              onChange={(e) => setForm({ ...form, minPricePerUnit: e.target.value })}
              placeholder="e.g., 2150"
              className="mm-input"
            />
            {errors.minPricePerUnit && (
              <p className="mt-1 text-xs text-red-600">{errors.minPricePerUnit}</p>
            )}
          </div>

          <div>
            <label htmlFor="crop-grade" className="mb-1 block text-xs font-bold text-slate-700">
              {t.crops.gradeLabel} *
            </label>
            <select
              id="crop-grade"
              value={form.qualityGrade}
              onChange={(e) => setForm({ ...form, qualityGrade: e.target.value as CropQualityGrade })}
              className="mm-input"
            >
              <option value="A">Grade A</option>
              <option value="B">Grade B</option>
              <option value="C">Grade C</option>
              <option value="organic">Organic Certified</option>
            </select>
          </div>
        </div>

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
          <div>
            <label htmlFor="crop-date" className="mb-1 block text-xs font-bold text-slate-700">
              {t.crops.harvestDateLabel} *
            </label>
            <input
              id="crop-date"
              type="date"
              value={form.harvestDate}
              onChange={(e) => setForm({ ...form, harvestDate: e.target.value })}
              className="mm-input"
            />
            {errors.harvestDate && <p className="mt-1 text-xs text-red-600">{errors.harvestDate}</p>}
          </div>

          <div>
            <label htmlFor="crop-until" className="mb-1 block text-xs font-bold text-slate-700">
              {t.crops.availableUntilLabel}
            </label>
            <input
              id="crop-until"
              type="date"
              value={form.availableUntil}
              onChange={(e) => setForm({ ...form, availableUntil: e.target.value })}
              className="mm-input"
            />
            {errors.availableUntil && (
              <p className="mt-1 text-xs text-red-600">{errors.availableUntil}</p>
            )}
          </div>

          <div>
            <label htmlFor="crop-status" className="mb-1 block text-xs font-bold text-slate-700">
              Initial Status *
            </label>
            <select
              id="crop-status"
              value={form.status}
              onChange={(e) => setForm({ ...form, status: e.target.value as 'active' | 'draft' })}
              className="mm-input"
            >
              <option value="active">{t.crops.publishListing}</option>
              <option value="draft">{t.crops.saveAsDraft}</option>
            </select>
          </div>
        </div>

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div>
            <label htmlFor="crop-state" className="mb-1 block text-xs font-bold text-slate-700">
              {t.crops.stateLabel} *
            </label>
            <input
              id="crop-state"
              type="text"
              value={form.state}
              onChange={(e) => setForm({ ...form, state: e.target.value })}
              className="mm-input"
            />
            {errors.state && <p className="mt-1 text-xs text-red-600">{errors.state}</p>}
          </div>

          <div>
            <label htmlFor="crop-district" className="mb-1 block text-xs font-bold text-slate-700">
              {t.crops.districtLabel} *
            </label>
            <input
              id="crop-district"
              type="text"
              value={form.district}
              onChange={(e) => setForm({ ...form, district: e.target.value })}
              placeholder="e.g., Nashik"
              className="mm-input"
            />
            {errors.district && <p className="mt-1 text-xs text-red-600">{errors.district}</p>}
          </div>
        </div>

        <div className="rounded-2xl border border-forest-100 bg-offwhite p-4">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <span className="text-xs font-bold text-forest-900">
              Farm Pickup Coordinates (Optional)
            </span>
            <button
              type="button"
              onClick={handleUseGps}
              disabled={locating}
              className="inline-flex items-center gap-1.5 rounded-xl border border-forest-200 bg-white px-3 py-1.5 text-xs font-bold text-forest hover:bg-forest-50"
            >
              <Crosshair className="h-3.5 w-3.5" />
              <span>{locating ? t.common.loading : t.crops.useGpsBtn}</span>
            </button>
          </div>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <input
              type="number"
              step="0.000001"
              value={form.latitude}
              onChange={(e) => setForm({ ...form, latitude: e.target.value })}
              placeholder="Latitude (e.g., 20.097500)"
              className="mm-input"
            />
            <input
              type="number"
              step="0.000001"
              value={form.longitude}
              onChange={(e) => setForm({ ...form, longitude: e.target.value })}
              placeholder="Longitude (e.g., 74.106500)"
              className="mm-input"
            />
          </div>
        </div>

        <div>
          <label htmlFor="crop-image-url" className="mb-1 block text-xs font-bold text-slate-700">
            Produce Photos (Optional, max 5)
          </label>
          <div className="mb-2 flex flex-wrap items-center gap-2">
            <input
              ref={fileInputRef}
              type="file"
              accept="image/jpeg,image/png,image/webp"
              onChange={(e) => void handleFileSelected(e, false)}
              className="hidden"
            />
            <button
              type="button"
              disabled={uploadingImage || imageUrls.length >= 5}
              onClick={() => fileInputRef.current?.click()}
              className="mm-btn-secondary px-4"
            >
              {uploadingImage ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  <span>{t.crops.uploadingPhoto}</span>
                </>
              ) : (
                <>
                  <Upload className="h-4 w-4" />
                  <span>{t.crops.uploadPhotoBtn}</span>
                </>
              )}
            </button>
            <span className="text-[11px] text-slate-500">{t.crops.uploadPhotoHint}</span>
          </div>
          <div className="flex gap-2">
            <input
              id="crop-image-url"
              type="url"
              value={imageInput}
              onChange={(e) => setImageInput(e.target.value)}
              placeholder="https://example.com/crop-photo.jpg"
              className="mm-input flex-1"
            />
            <button type="button" onClick={handleAddImageUrl} className="mm-btn-secondary px-4">
              <Plus className="h-4 w-4" />
              <span>Add</span>
            </button>
          </div>
          {errors.imageInput && <p className="mt-1 text-xs text-red-600">{errors.imageInput}</p>}
          {imageUrls.length > 0 && (
            <div className="mt-3 flex flex-wrap gap-2.5">
              {imageUrls.map((url, idx) => (
                <div
                  key={`${url}-${idx}`}
                  className="group relative flex items-center gap-2 rounded-xl border border-forest-200 bg-forest-50 p-1.5 pr-2 text-xs font-medium text-forest-900"
                >
                  <img
                    src={resolveCropMediaUrl(url)}
                    alt={`Crop photo ${idx + 1}`}
                    className="h-10 w-10 rounded-lg object-cover"
                  />
                  <span className="max-w-[140px] truncate">
                    {idx === 0 ? 'Primary photo' : `Photo ${idx + 1}`}
                  </span>
                  <button
                    type="button"
                    onClick={() => setImageUrls((prev) => prev.filter((_, i) => i !== idx))}
                    aria-label={t.crops.removePhoto}
                    title={t.crops.removePhoto}
                    className="rounded-md p-1 text-slate-500 hover:bg-red-50 hover:text-red-600"
                  >
                    <X className="h-3.5 w-3.5" />
                  </button>
                </div>
              ))}
            </div>
          )}

          <div className="mt-4 flex flex-col gap-4 rounded-2xl border border-forest-100 bg-offwhite p-4 sm:flex-row sm:items-center">
            <CropImage
              src={imageUrls[0]}
              alt={form.cropName.trim() || form.category || t.marketplace.noImageFallback}
              cropName={form.cropName}
              category={form.category}
              className="h-36 w-full shrink-0 rounded-xl border border-forest-100 sm:w-48"
            />
            <div className="min-w-0 flex-1 space-y-1">
              <p className="text-xs font-bold uppercase tracking-wide text-forest-800">
                {t.crops.previewTitle}
              </p>
              <p className="truncate text-sm font-extrabold text-forest-900">
                {form.cropName.trim() || form.category}
                {form.variety.trim() ? ` (${form.variety.trim()})` : ''}
              </p>
              <p className="text-xs text-slate-600">
                {imageUrls.length > 0 ? t.crops.previewUploadedNote : t.crops.previewIllustrativeNote}
              </p>
              {imageUrls.length > 0 && (
                <button
                  type="button"
                  disabled={uploadingImage}
                  onClick={() => fileInputRef.current?.click()}
                  className="mt-1 inline-flex items-center gap-1 text-xs font-bold text-forest hover:underline"
                >
                  <ImagePlus className="h-3.5 w-3.5" />
                  <span>{t.crops.uploadPhotoBtn}</span>
                </button>
              )}
            </div>
          </div>
        </div>

        <div>
          <label htmlFor="crop-desc" className="mb-1 block text-xs font-bold text-slate-700">
            {t.crops.descriptionLabel}
          </label>
          <textarea
            id="crop-desc"
            rows={3}
            value={form.description}
            onChange={(e) => setForm({ ...form, description: e.target.value })}
            placeholder="Describe moisture level, bag weight, and loading accessibility..."
            className="mm-input"
          />
        </div>

        <div className="flex justify-end gap-3 border-t border-slate-100 pt-4">
          <Link to={ROUTES.FARMER.CROPS} className="mm-btn-secondary">
            {t.common.cancel}
          </Link>
          <button type="submit" disabled={submitting} className="mm-btn-primary">
            {submitting ? (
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
    </DashboardLayout>
  );
};
