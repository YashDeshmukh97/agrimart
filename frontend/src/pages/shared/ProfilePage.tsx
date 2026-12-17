import React, { useCallback, useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { AlertCircle, KeyRound, Loader2, RefreshCw } from 'lucide-react';
import { BuyerBusinessType, logoutAllSessions } from '../../api/auth';
import { ApiError } from '../../api/client';
import {
  changePassword,
  getProfile,
  ProfileResponse,
  updateBaseProfile,
  updateBuyerProfile,
  updateFarmerProfile,
} from '../../api/profile';
import { DashboardLayout } from '../../components/layout/DashboardLayout';
import { LoadingSpinner } from '../../components/ui/LoadingSpinner';
import { PageHeader } from '../../components/ui/PageHeader';
import { useAuth } from '../../context/AuthContext';
import { useLanguage } from '../../context/LanguageContext';
import { useToast } from '../../context/ToastContext';
import { ROUTES } from '../../routes/routeConfig';
import { LanguageCode, UserRole } from '../../types';

interface ProfilePageProps {
  role: UserRole;
}

export const ProfilePage: React.FC<ProfilePageProps> = ({ role }) => {
  const { t, setLanguage } = useLanguage();
  const { setAuthenticatedUser, logout } = useAuth();
  const { showToast } = useToast();
  const navigate = useNavigate();

  const [profile, setProfile] = useState<ProfileResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);

  // Base Profile Form
  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [preferredLanguage, setPreferredLanguage] = useState<LanguageCode>('en');
  const [stateName, setStateName] = useState('');
  const [district, setDistrict] = useState('');
  const [villageOrCity, setVillageOrCity] = useState('');
  const [address, setAddress] = useState('');
  const [savingBase, setSavingBase] = useState(false);

  // Farmer Profile Form
  const [farmSizeAcres, setFarmSizeAcres] = useState('');
  const [primaryCropsText, setPrimaryCropsText] = useState('');
  const [fpoName, setFpoName] = useState('');
  const [upiId, setUpiId] = useState('');
  const [bankLast4, setBankLast4] = useState('');
  const [kycDocRef, setKycDocRef] = useState('');
  const [savingRoleProfile, setSavingRoleProfile] = useState(false);

  // Buyer Profile Form
  const [businessName, setBusinessName] = useState('');
  const [businessType, setBusinessType] = useState<BuyerBusinessType>('wholesaler');
  const [gstNumber, setGstNumber] = useState('');
  const [mandiLicenseNo, setMandiLicenseNo] = useState('');
  const [preferredCategoriesText, setPreferredCategoriesText] = useState('');

  // Password Change Form
  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [savingPassword, setSavingPassword] = useState(false);

  const hydrateForms = useCallback((data: ProfileResponse) => {
    setProfile(data);
    setFullName(data.full_name);
    setEmail(data.email ?? '');
    setPreferredLanguage(data.preferred_language);
    setStateName(data.state);
    setDistrict(data.district);
    setVillageOrCity(data.village_or_city ?? '');
    setAddress(data.address ?? '');

    if (data.farmer_profile) {
      setFarmSizeAcres(
        data.farmer_profile.farm_size_acres !== null
          ? String(data.farmer_profile.farm_size_acres)
          : ''
      );
      setPrimaryCropsText(data.farmer_profile.primary_crops.join(', '));
      setFpoName(data.farmer_profile.fpo_name ?? '');
      setUpiId(data.farmer_profile.upi_id ?? '');
      setBankLast4(data.farmer_profile.bank_account_last4 ?? '');
      setKycDocRef(data.farmer_profile.kyc_doc_ref ?? '');
    }

    if (data.buyer_profile) {
      setBusinessName(data.buyer_profile.business_name);
      setBusinessType(data.buyer_profile.business_type);
      setGstNumber(data.buyer_profile.gst_number ?? '');
      setMandiLicenseNo(data.buyer_profile.mandi_license_no ?? '');
      setPreferredCategoriesText(data.buyer_profile.preferred_categories.join(', '));
    }
  }, []);

  const fetchProfile = useCallback(async () => {
    setLoading(true);
    setLoadError(null);
    try {
      const data = await getProfile();
      hydrateForms(data);
    } catch (err) {
      setLoadError(err instanceof ApiError ? err.message : 'Failed to load profile.');
    } finally {
      setLoading(false);
    }
  }, [hydrateForms]);

  useEffect(() => {
    void fetchProfile();
  }, [fetchProfile]);

  const handleSaveBase = async (event: React.FormEvent) => {
    event.preventDefault();
    if (fullName.trim().length < 2 || stateName.trim().length < 2 || district.trim().length < 2) {
      showToast({
        type: 'error',
        title: 'Validation Error',
        description: 'Full name, state, and district are required.',
      });
      return;
    }

    const trimmedEmail = email.trim();
    if (trimmedEmail && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(trimmedEmail)) {
      showToast({
        type: 'error',
        title: 'Validation Error',
        description: 'Please enter a valid email address.',
      });
      return;
    }

    setSavingBase(true);
    try {
      const updated = await updateBaseProfile({
        full_name: fullName.trim(),
        email: trimmedEmail || null,
        preferred_language: preferredLanguage,
        state: stateName.trim(),
        district: district.trim(),
        village_or_city: villageOrCity.trim() || null,
        address: address.trim() || null,
      });
      hydrateForms(updated);
      setLanguage(updated.preferred_language);
      setAuthenticatedUser({
        id: updated.id,
        full_name: updated.full_name,
        phone: updated.phone,
        email: updated.email,
        role: updated.role,
        preferred_language: updated.preferred_language,
        verification_status: updated.verification_status,
        state: updated.state,
        district: updated.district,
        village_or_city: updated.village_or_city,
      });
      showToast({
        type: 'success',
        title: 'Profile Updated',
        description: 'Your personal and location details have been updated.',
      });
    } catch (err) {
      showToast({
        type: 'error',
        title: 'Update Failed',
        description: err instanceof ApiError ? err.message : 'Could not update profile.',
      });
    } finally {
      setSavingBase(false);
    }
  };

  const handleSaveFarmerDetails = async (event: React.FormEvent) => {
    event.preventDefault();
    if (bankLast4.trim() && !/^\d{4}$/.test(bankLast4.trim())) {
      showToast({
        type: 'error',
        title: 'Validation Error',
        description: 'Bank account last 4 digits must be exactly 4 numeric digits.',
      });
      return;
    }

    setSavingRoleProfile(true);
    try {
      const updatedFarmer = await updateFarmerProfile({
        farm_size_acres: farmSizeAcres.trim() ? Number(farmSizeAcres) : null,
        primary_crops: primaryCropsText
          .split(',')
          .map((item) => item.trim())
          .filter(Boolean),
        fpo_name: fpoName.trim() || null,
        upi_id: upiId.trim() || null,
        bank_account_last4: bankLast4.trim() || null,
        kyc_doc_ref: kycDocRef.trim() || null,
      });
      setProfile((prev) => (prev ? { ...prev, farmer_profile: updatedFarmer } : prev));
      showToast({
        type: 'success',
        title: 'Farmer Details Saved',
        description: 'Farm size, crops, and payout metadata updated.',
      });
    } catch (err) {
      showToast({
        type: 'error',
        title: 'Save Failed',
        description: err instanceof ApiError ? err.message : 'Could not update farmer profile.',
      });
    } finally {
      setSavingRoleProfile(false);
    }
  };

  const handleSaveBuyerDetails = async (event: React.FormEvent) => {
    event.preventDefault();
    if (businessName.trim().length < 2) {
      showToast({
        type: 'error',
        title: 'Validation Error',
        description: 'Business name must be at least 2 characters.',
      });
      return;
    }

    setSavingRoleProfile(true);
    try {
      const updatedBuyer = await updateBuyerProfile({
        business_name: businessName.trim(),
        business_type: businessType,
        gst_number: gstNumber.trim() || null,
        mandi_license_no: mandiLicenseNo.trim() || null,
        preferred_categories: preferredCategoriesText
          .split(',')
          .map((item) => item.trim())
          .filter(Boolean),
      });
      setProfile((prev) => (prev ? { ...prev, buyer_profile: updatedBuyer } : prev));
      showToast({
        type: 'success',
        title: 'Buyer Details Saved',
        description: 'Business and procurement preferences updated.',
      });
    } catch (err) {
      showToast({
        type: 'error',
        title: 'Save Failed',
        description: err instanceof ApiError ? err.message : 'Could not update buyer profile.',
      });
    } finally {
      setSavingRoleProfile(false);
    }
  };

  const handleChangePassword = async (event: React.FormEvent) => {
    event.preventDefault();
    if (currentPassword.length < 8 || newPassword.length < 8) {
      showToast({
        type: 'error',
        title: 'Validation Error',
        description: 'Passwords must be at least 8 characters.',
      });
      return;
    }
    if (newPassword !== confirmPassword) {
      showToast({
        type: 'error',
        title: 'Validation Error',
        description: 'New password and confirmation do not match.',
      });
      return;
    }

    setSavingPassword(true);
    try {
      const result = await changePassword({
        current_password: currentPassword,
        new_password: newPassword,
      });
      setCurrentPassword('');
      setNewPassword('');
      setConfirmPassword('');
      showToast({
        type: 'success',
        title: 'Password Updated',
        description: result.message,
      });
      await logout();
      navigate(ROUTES.PUBLIC.LOGIN, { replace: true });
    } catch (err) {
      showToast({
        type: 'error',
        title: 'Password Update Failed',
        description: err instanceof ApiError ? err.message : 'Could not update password.',
      });
    } finally {
      setSavingPassword(false);
    }
  };

  const handleRevokeAllSessions = async () => {
    try {
      const res = await logoutAllSessions();
      showToast({
        type: 'info',
        title: 'All Sessions Revoked',
        description: res.message,
      });
      await logout();
      navigate(ROUTES.PUBLIC.LOGIN, { replace: true });
    } catch (err) {
      showToast({
        type: 'error',
        title: 'Revocation Failed',
        description: err instanceof ApiError ? err.message : 'Unable to revoke sessions.',
      });
    }
  };

  const titleRole =
    role === 'farmer'
      ? 'Farmer Profile'
      : role === 'buyer'
        ? 'Buyer Profile'
        : role === 'transporter'
          ? 'Transporter Profile'
          : 'Admin Profile';

  return (
    <DashboardLayout role={role}>
      <PageHeader
        title={titleRole}
        subtitle={t.profile.subtitle}
      />

      {loading ? (
        <LoadingSpinner label={t.common.loading} />
      ) : loadError || !profile ? (
        <div className="mm-card flex flex-col items-center justify-center p-8 text-center">
          <AlertCircle className="h-8 w-8 text-red-600" />
          <p className="mt-3 text-sm font-bold text-slate-900">{loadError ?? 'Profile unavailable'}</p>
          <button type="button" onClick={() => void fetchProfile()} className="mm-btn-primary mt-4">
            <RefreshCw className="h-4 w-4" />
            <span>{t.common.retry}</span>
          </button>
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          <div className="space-y-6 lg:col-span-4">
            <div className="mm-card p-6">
              <div className="flex items-center justify-between gap-2">
                <span className="rounded-lg bg-forest-50 px-3 py-1 text-xs font-bold uppercase text-forest">
                  {profile.role} Account
                </span>
              </div>

              <h2 className="mt-4 text-lg font-extrabold text-forest-900">{profile.full_name}</h2>
              <p className="mt-1 text-sm text-slate-600">
                {profile.district}, {profile.state}
              </p>
              <div className="mt-4 space-y-1.5 border-t border-slate-100 pt-4 text-xs text-slate-600">
                <p>
                  <strong>Phone:</strong> {profile.phone}
                </p>
                <p>
                  <strong>Email:</strong> {profile.email ?? 'Not provided'}
                </p>
                <p>
                  <strong>Language:</strong> {profile.preferred_language.toUpperCase()}
                </p>
              </div>
            </div>

            <form onSubmit={handleChangePassword} className="mm-card space-y-4 p-6">
              <div className="flex items-center gap-2 text-sm font-bold text-forest-900">
                <KeyRound className="h-4 w-4 text-leaf-600" />
                <span>Change Password</span>
              </div>

              <div>
                <label htmlFor="pw-current" className="mb-1 block text-xs font-bold text-slate-700">
                  Current Password *
                </label>
                <input
                  id="pw-current"
                  type="password"
                  value={currentPassword}
                  onChange={(e) => setCurrentPassword(e.target.value)}
                  className="mm-input"
                />
              </div>

              <div>
                <label htmlFor="pw-new" className="mb-1 block text-xs font-bold text-slate-700">
                  New Password *
                </label>
                <input
                  id="pw-new"
                  type="password"
                  value={newPassword}
                  onChange={(e) => setNewPassword(e.target.value)}
                  className="mm-input"
                />
              </div>

              <div>
                <label htmlFor="pw-confirm" className="mb-1 block text-xs font-bold text-slate-700">
                  Confirm New Password *
                </label>
                <input
                  id="pw-confirm"
                  type="password"
                  value={confirmPassword}
                  onChange={(e) => setConfirmPassword(e.target.value)}
                  className="mm-input"
                />
              </div>

              <button type="submit" disabled={savingPassword} className="mm-btn-secondary w-full">
                {savingPassword ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" />
                    <span>Updating...</span>
                  </>
                ) : (
                  <span>{t.profile.updatePassword}</span>
                )}
              </button>

              <button
                type="button"
                onClick={() => void handleRevokeAllSessions()}
                className="w-full rounded-xl border border-red-200 bg-red-50 px-4 py-2.5 text-xs font-bold text-red-700 transition hover:bg-red-100"
              >
                Sign Out All Active Sessions
              </button>
            </form>
          </div>

          <div className="space-y-6 lg:col-span-8">
            <form onSubmit={handleSaveBase} className="mm-card space-y-4 p-6">
              <h2 className="text-base font-extrabold text-forest-900">
                {t.profile.personalTitle}
              </h2>

              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                <div>
                  <label htmlFor="prof-name" className="mb-1 block text-xs font-bold text-slate-700">
                    {t.profile.fullName} *
                  </label>
                  <input
                    id="prof-name"
                    type="text"
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                    className="mm-input"
                  />
                </div>

                <div>
                  <label htmlFor="prof-lang" className="mb-1 block text-xs font-bold text-slate-700">
                    {t.profile.language}
                  </label>
                  <select
                    id="prof-lang"
                    value={preferredLanguage}
                    onChange={(e) => setPreferredLanguage(e.target.value as LanguageCode)}
                    className="mm-input"
                  >
                    <option value="en">English</option>
                    <option value="hi">हिन्दी (Hindi)</option>
                    <option value="mr">मराठी (Marathi)</option>
                  </select>
                </div>
              </div>

              <div>
                <label htmlFor="prof-email" className="mb-1 block text-xs font-bold text-slate-700">
                  {t.profile.email}
                </label>
                <input
                  id="prof-email"
                  type="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="farmer@example.com"
                  className="mm-input"
                />
                <p className="mt-1 text-[11px] text-slate-500">{t.profile.emailHint}</p>
              </div>

              <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
                <div>
                  <label htmlFor="prof-state" className="mb-1 block text-xs font-bold text-slate-700">
                    {t.profile.state} *
                  </label>
                  <input
                    id="prof-state"
                    type="text"
                    value={stateName}
                    onChange={(e) => setStateName(e.target.value)}
                    className="mm-input"
                  />
                </div>

                <div>
                  <label htmlFor="prof-district" className="mb-1 block text-xs font-bold text-slate-700">
                    {t.profile.district} *
                  </label>
                  <input
                    id="prof-district"
                    type="text"
                    value={district}
                    onChange={(e) => setDistrict(e.target.value)}
                    className="mm-input"
                  />
                </div>

                <div>
                  <label htmlFor="prof-village" className="mb-1 block text-xs font-bold text-slate-700">
                    {t.profile.villageOrCity}
                  </label>
                  <input
                    id="prof-village"
                    type="text"
                    value={villageOrCity}
                    onChange={(e) => setVillageOrCity(e.target.value)}
                    className="mm-input"
                  />
                </div>
              </div>

              <div>
                <label htmlFor="prof-address" className="mb-1 block text-xs font-bold text-slate-700">
                  {t.profile.address}
                </label>
                <input
                  id="prof-address"
                  type="text"
                  value={address}
                  onChange={(e) => setAddress(e.target.value)}
                  placeholder="Farm / warehouse address"
                  className="mm-input"
                />
              </div>

              <div className="flex justify-end border-t border-slate-100 pt-4">
                <button type="submit" disabled={savingBase} className="mm-btn-primary">
                  {savingBase ? (
                    <>
                      <Loader2 className="h-4 w-4 animate-spin" />
                      <span>{t.common.saving}</span>
                    </>
                  ) : (
                    <span>{t.profile.savePersonal}</span>
                  )}
                </button>
              </div>
            </form>

            {profile.role === 'farmer' && (
              <form onSubmit={handleSaveFarmerDetails} className="mm-card space-y-4 p-6">
                <h2 className="text-base font-extrabold text-forest-900">
                  {t.profile.farmerTitle}
                </h2>

                <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                  <div>
                    <label htmlFor="farmer-size" className="mb-1 block text-xs font-bold text-slate-700">
                      Farm Size (Acres)
                    </label>
                    <input
                      id="farmer-size"
                      type="number"
                      min="0"
                      step="0.01"
                      value={farmSizeAcres}
                      onChange={(e) => setFarmSizeAcres(e.target.value)}
                      className="mm-input"
                    />
                  </div>

                  <div>
                    <label htmlFor="farmer-fpo" className="mb-1 block text-xs font-bold text-slate-700">
                      FPO / Cooperative Name
                    </label>
                    <input
                      id="farmer-fpo"
                      type="text"
                      value={fpoName}
                      onChange={(e) => setFpoName(e.target.value)}
                      placeholder="e.g., Niphad Onion Producers FPO"
                      className="mm-input"
                    />
                  </div>
                </div>

                <div>
                  <label htmlFor="farmer-crops" className="mb-1 block text-xs font-bold text-slate-700">
                    Primary Crops (comma-separated)
                  </label>
                  <input
                    id="farmer-crops"
                    type="text"
                    value={primaryCropsText}
                    onChange={(e) => setPrimaryCropsText(e.target.value)}
                    placeholder="e.g., Onion, Wheat, Soybean"
                    className="mm-input"
                  />
                </div>

                <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
                  <div>
                    <label htmlFor="farmer-upi" className="mb-1 block text-xs font-bold text-slate-700">
                      UPI ID
                    </label>
                    <input
                      id="farmer-upi"
                      type="text"
                      value={upiId}
                      onChange={(e) => setUpiId(e.target.value)}
                      placeholder="name@upi"
                      className="mm-input"
                    />
                  </div>

                  <div>
                    <label htmlFor="farmer-bank" className="mb-1 block text-xs font-bold text-slate-700">
                      Bank Account Last 4
                    </label>
                    <input
                      id="farmer-bank"
                      type="text"
                      maxLength={4}
                      value={bankLast4}
                      onChange={(e) => setBankLast4(e.target.value)}
                      placeholder="4321"
                      className="mm-input"
                    />
                  </div>

                  <div>
                    <label htmlFor="farmer-kyc" className="mb-1 block text-xs font-bold text-slate-700">
                      KYC Document Reference
                    </label>
                    <input
                      id="farmer-kyc"
                      type="text"
                      value={kycDocRef}
                      onChange={(e) => setKycDocRef(e.target.value)}
                      placeholder="e.g., KCC-2026-991"
                      className="mm-input"
                    />
                  </div>
                </div>

                <div className="flex justify-end border-t border-slate-100 pt-4">
                  <button type="submit" disabled={savingRoleProfile} className="mm-btn-primary">
                    {savingRoleProfile ? (
                      <>
                        <Loader2 className="h-4 w-4 animate-spin" />
                        <span>{t.common.saving}</span>
                      </>
                    ) : (
                      <span>{t.profile.saveFarmer}</span>
                    )}
                  </button>
                </div>
              </form>
            )}

            {profile.role === 'buyer' && (
              <form onSubmit={handleSaveBuyerDetails} className="mm-card space-y-4 p-6">
                <h2 className="text-base font-extrabold text-forest-900">
                  {t.profile.buyerTitle}
                </h2>

                <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                  <div>
                    <label htmlFor="buyer-biz" className="mb-1 block text-xs font-bold text-slate-700">
                      {t.profile.businessName} *
                    </label>
                    <input
                      id="buyer-biz"
                      type="text"
                      value={businessName}
                      onChange={(e) => setBusinessName(e.target.value)}
                      className="mm-input"
                    />
                  </div>

                  <div>
                    <label htmlFor="buyer-type" className="mb-1 block text-xs font-bold text-slate-700">
                      {t.profile.businessType} *
                    </label>
                    <select
                      id="buyer-type"
                      value={businessType}
                      onChange={(e) => setBusinessType(e.target.value as BuyerBusinessType)}
                      className="mm-input"
                    >
                      <option value="wholesaler">Wholesaler</option>
                      <option value="retailer">Retailer</option>
                      <option value="processor">Processor</option>
                      <option value="exporter">Exporter</option>
                      <option value="mandi_trader">Mandi Trader</option>
                      <option value="fpo_buyer">FPO Buyer</option>
                    </select>
                  </div>
                </div>

                <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                  <div>
                    <label htmlFor="buyer-gst" className="mb-1 block text-xs font-bold text-slate-700">
                      {t.profile.gstNumber}
                    </label>
                    <input
                      id="buyer-gst"
                      type="text"
                      value={gstNumber}
                      onChange={(e) => setGstNumber(e.target.value)}
                      placeholder="e.g., 27ABCDE1234F1Z5"
                      className="mm-input"
                    />
                  </div>

                  <div>
                    <label htmlFor="buyer-lic" className="mb-1 block text-xs font-bold text-slate-700">
                      {t.profile.licenseNumber}
                    </label>
                    <input
                      id="buyer-lic"
                      type="text"
                      value={mandiLicenseNo}
                      onChange={(e) => setMandiLicenseNo(e.target.value)}
                      className="mm-input"
                    />
                  </div>
                </div>

                <div>
                  <label htmlFor="buyer-cats" className="mb-1 block text-xs font-bold text-slate-700">
                    Preferred Categories (comma-separated)
                  </label>
                  <input
                    id="buyer-cats"
                    type="text"
                    value={preferredCategoriesText}
                    onChange={(e) => setPreferredCategoriesText(e.target.value)}
                    placeholder="e.g., Vegetables, Grains, Oilseeds"
                    className="mm-input"
                  />
                </div>

                <div className="flex justify-end border-t border-slate-100 pt-4">
                  <button type="submit" disabled={savingRoleProfile} className="mm-btn-primary">
                    {savingRoleProfile ? (
                      <>
                        <Loader2 className="h-4 w-4 animate-spin" />
                        <span>Saving...</span>
                      </>
                    ) : (
                      <span>Save Buyer Details</span>
                    )}
                  </button>
                </div>
              </form>
            )}

            {profile.role === 'transporter' && profile.transporter_profile && (
              <div className="mm-card space-y-4 p-6">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h2 className="text-base font-extrabold text-forest-900">
                    Transporter Fleet & Verification Details
                  </h2>
                  <span className="rounded-full border border-emerald-200 bg-emerald-50 px-3 py-1 text-xs font-bold text-emerald-800">
                    {profile.transporter_profile.account_status.replace(/_/g, ' ')}
                  </span>
                </div>

                <div className="grid grid-cols-1 gap-4 text-sm sm:grid-cols-2">
                  <div>
                    <p className="text-xs font-bold text-slate-500">Transport Business Name</p>
                    <p className="font-semibold text-slate-900">
                      {profile.transporter_profile.transport_business_name}
                    </p>
                  </div>
                  <div>
                    <p className="text-xs font-bold text-slate-500">Vehicle Type</p>
                    <p className="font-semibold capitalize text-slate-900">
                      {profile.transporter_profile.vehicle_type.replace(/_/g, ' ')}
                    </p>
                  </div>
                  <div>
                    <p className="text-xs font-bold text-slate-500">Vehicle Registration</p>
                    <p className="font-mono font-semibold text-slate-900">
                      {profile.transporter_profile.vehicle_registration_ref}
                    </p>
                  </div>
                  <div>
                    <p className="text-xs font-bold text-slate-500">Availability Status</p>
                    <p className="font-semibold capitalize text-slate-900">
                      {profile.transporter_profile.availability_status}
                    </p>
                  </div>
                </div>

                <div>
                  <p className="text-xs font-bold text-slate-500">Service Regions</p>
                  <div className="mt-1.5 flex flex-wrap gap-1.5">
                    {profile.transporter_profile.service_regions.map((region) => (
                      <span
                        key={region}
                        className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-semibold text-slate-700"
                      >
                        {region}
                      </span>
                    ))}
                  </div>
                </div>

                <p className="border-t border-slate-100 pt-3 text-xs text-slate-500">
                  Fleet registration and account verification status are managed by Agrimart Admin Operations.
                </p>
              </div>
            )}
          </div>
        </div>
      )}
    </DashboardLayout>
  );
};
