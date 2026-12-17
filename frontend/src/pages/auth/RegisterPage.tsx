import React, { useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { AlertCircle, Loader2, UserPlus } from 'lucide-react';
import { BuyerBusinessType } from '../../api/auth';
import { ApiError } from '../../api/client';
import { Footer } from '../../components/layout/Footer';
import { Navbar } from '../../components/layout/Navbar';
import { useAuth } from '../../context/AuthContext';
import { useLanguage } from '../../context/LanguageContext';
import { useToast } from '../../context/ToastContext';
import { getRoleDashboardPath, ROUTES } from '../../routes/routeConfig';
import { LanguageCode } from '../../types';

export const RegisterPage: React.FC = () => {
  const { register } = useAuth();
  const { t } = useLanguage();
  const { showToast } = useToast();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();

  const roleParam = searchParams.get('role');
  const initialRole: 'farmer' | 'buyer' | 'transporter' =
    roleParam === 'buyer'
      ? 'buyer'
      : roleParam === 'transporter'
        ? 'transporter'
        : 'farmer';

  const [role, setRole] = useState<'farmer' | 'buyer' | 'transporter'>(initialRole);
  const [fullName, setFullName] = useState('');
  const [phone, setPhone] = useState('');
  const [email, setEmail] = useState('');
  const [stateName, setStateName] = useState('Maharashtra');
  const [district, setDistrict] = useState('');
  const [villageOrCity, setVillageOrCity] = useState('');
  const [preferredLanguage, setPreferredLanguage] = useState<LanguageCode>('en');
  const [businessName, setBusinessName] = useState('');
  const [businessType, setBusinessType] = useState<BuyerBusinessType>('wholesaler');
  const [password, setPassword] = useState('');
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [apiError, setApiError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (event: React.FormEvent) => {
    event.preventDefault();
    setApiError(null);
    const nextErrors: Record<string, string> = {};

    if (fullName.trim().length < 2) {
      nextErrors.fullName = t.auth.errFullName;
    }
    const normalizedPhone = phone.replace(/[\s\-()]/g, '').replace(/^(\+91|91)/, '');
    if (!/^[6-9]\d{9}$/.test(normalizedPhone)) {
      nextErrors.phone = t.auth.errPhone;
    }
    if (email.trim() && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim())) {
      nextErrors.email = t.auth.errEmail;
    }
    if (stateName.trim().length < 2) {
      nextErrors.stateName = t.auth.errState;
    }
    if (district.trim().length < 2) {
      nextErrors.district = t.auth.errDistrict;
    }
    if (role === 'buyer' && businessName.trim() && businessName.trim().length < 2) {
      nextErrors.businessName = t.auth.errBusinessName;
    }
    if (password.length < 8) {
      nextErrors.password = t.auth.errPassword;
    }

    setErrors(nextErrors);
    if (Object.keys(nextErrors).length > 0) return;

    setSubmitting(true);
    try {
      const user = await register({
        full_name: fullName.trim(),
        phone: normalizedPhone,
        email: email.trim() || null,
        password,
        role,
        preferred_language: preferredLanguage,
        state: stateName.trim(),
        district: district.trim(),
        village_or_city: villageOrCity.trim() || null,
        business_name: role === 'buyer' && businessName.trim() ? businessName.trim() : null,
        business_type: role === 'buyer' ? businessType : null,
      });

      showToast({
        type: 'success',
        title: t.auth.accountCreated,
        description: `${t.auth.welcomeToBrand}, ${user.full_name}.`,
      });
      navigate(getRoleDashboardPath(user.role), { replace: true });
    } catch (err) {
      const message =
        err instanceof ApiError
          ? err.message
          : t.auth.registerFailed;
      setApiError(message);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="flex min-h-screen flex-col bg-offwhite">
      <Navbar variant="public" />

      <main className="mx-auto flex w-full max-w-xl flex-1 flex-col justify-center px-4 py-10">
        <div className="mm-card p-7">
          <div className="mb-5 flex items-center gap-3">
            <div className="flex h-11 w-11 items-center justify-center rounded-2xl bg-forest text-gold">
              <UserPlus className="h-5 w-5" />
            </div>
            <div>
              <h1 className="text-2xl font-extrabold text-forest-900">{t.auth.registerTitle}</h1>
              <p className="text-sm text-slate-600">
                {t.auth.registerSubtitle}
              </p>
            </div>
          </div>

          {apiError && (
            <div
              role="alert"
              className="mb-5 flex items-start gap-2.5 rounded-xl border border-red-200 bg-red-50 p-3.5 text-xs font-medium text-red-700"
            >
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
              <span>{apiError}</span>
            </div>
          )}

          <form onSubmit={handleSubmit} noValidate className="space-y-4">
            <div>
              <span className="mb-1.5 block text-xs font-bold text-slate-700">{t.auth.accountRole}</span>
              <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-3">
                {(['farmer', 'buyer', 'transporter'] as const).map((opt) => (
                  <button
                    key={opt}
                    type="button"
                    onClick={() => setRole(opt)}
                    className={`min-h-[44px] rounded-xl border px-3 py-2.5 text-sm font-bold capitalize transition ${
                      role === opt
                        ? 'border-forest bg-forest text-white shadow-sm'
                        : 'border-slate-200 bg-white text-slate-700 hover:bg-forest-50'
                    }`}
                  >
                    {opt === 'farmer'
                      ? t.auth.roleFarmer
                      : opt === 'buyer'
                        ? t.auth.roleBuyer
                        : t.auth.roleTransporter}
                  </button>
                ))}
              </div>
            </div>

            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div>
                <label htmlFor="reg-name" className="mb-1 block text-xs font-bold text-slate-700">
                  {t.auth.fullNameLabel}
                </label>
                <input
                  id="reg-name"
                  type="text"
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  placeholder={t.auth.fullNamePlaceholder}
                  className="mm-input"
                />
                {errors.fullName && <p className="mt-1 text-xs text-red-600">{errors.fullName}</p>}
              </div>

              <div>
                <label htmlFor="reg-phone" className="mb-1 block text-xs font-bold text-slate-700">
                  {t.auth.mobileLabel}
                </label>
                <input
                  id="reg-phone"
                  type="tel"
                  value={phone}
                  onChange={(e) => setPhone(e.target.value)}
                  placeholder={t.auth.mobilePlaceholder}
                  className="mm-input"
                />
                {errors.phone && <p className="mt-1 text-xs text-red-600">{errors.phone}</p>}
              </div>
            </div>

            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div>
                <label htmlFor="reg-email" className="mb-1 block text-xs font-bold text-slate-700">
                  {t.auth.emailLabel}
                </label>
                <input
                  id="reg-email"
                  type="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder={t.auth.emailPlaceholder}
                  className="mm-input"
                />
                {errors.email && <p className="mt-1 text-xs text-red-600">{errors.email}</p>}
              </div>

              <div>
                <label htmlFor="reg-lang" className="mb-1 block text-xs font-bold text-slate-700">
                  {t.auth.preferredLanguage}
                </label>
                <select
                  id="reg-lang"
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

            <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
              <div>
                <label htmlFor="reg-state" className="mb-1 block text-xs font-bold text-slate-700">
                  {t.auth.stateLabel}
                </label>
                <input
                  id="reg-state"
                  type="text"
                  value={stateName}
                  onChange={(e) => setStateName(e.target.value)}
                  className="mm-input"
                />
                {errors.stateName && (
                  <p className="mt-1 text-xs text-red-600">{errors.stateName}</p>
                )}
              </div>

              <div>
                <label htmlFor="reg-district" className="mb-1 block text-xs font-bold text-slate-700">
                  {t.auth.districtLabel}
                </label>
                <input
                  id="reg-district"
                  type="text"
                  value={district}
                  onChange={(e) => setDistrict(e.target.value)}
                  placeholder={t.auth.districtPlaceholder}
                  className="mm-input"
                />
                {errors.district && <p className="mt-1 text-xs text-red-600">{errors.district}</p>}
              </div>

              <div>
                <label htmlFor="reg-village" className="mb-1 block text-xs font-bold text-slate-700">
                  {t.auth.villageLabel}
                </label>
                <input
                  id="reg-village"
                  type="text"
                  value={villageOrCity}
                  onChange={(e) => setVillageOrCity(e.target.value)}
                  placeholder={t.auth.villagePlaceholder}
                  className="mm-input"
                />
              </div>
            </div>

            {role === 'buyer' && (
              <div className="grid grid-cols-1 gap-4 rounded-2xl border border-forest-100 bg-offwhite p-4 sm:grid-cols-2">
                <div>
                  <label
                    htmlFor="reg-biz-name"
                    className="mb-1 block text-xs font-bold text-slate-700"
                  >
                    {t.auth.businessNameLabel}
                  </label>
                  <input
                    id="reg-biz-name"
                    type="text"
                    value={businessName}
                    onChange={(e) => setBusinessName(e.target.value)}
                    placeholder={t.auth.businessNamePlaceholder}
                    className="mm-input"
                  />
                  {errors.businessName && (
                    <p className="mt-1 text-xs text-red-600">{errors.businessName}</p>
                  )}
                </div>

                <div>
                  <label
                    htmlFor="reg-biz-type"
                    className="mb-1 block text-xs font-bold text-slate-700"
                  >
                    {t.auth.businessTypeLabel}
                  </label>
                  <select
                    id="reg-biz-type"
                    value={businessType}
                    onChange={(e) => setBusinessType(e.target.value as BuyerBusinessType)}
                    className="mm-input"
                  >
                    <option value="wholesaler">{t.auth.businessTypeWholesaler}</option>
                    <option value="retailer">{t.auth.businessTypeRetailer}</option>
                    <option value="processor">{t.auth.businessTypeProcessor}</option>
                    <option value="exporter">{t.auth.businessTypeExporter}</option>
                    <option value="mandi_trader">{t.auth.businessTypeMandiTrader}</option>
                    <option value="fpo_buyer">{t.auth.businessTypeFpoBuyer}</option>
                  </select>
                </div>
              </div>
            )}

            <div>
              <label htmlFor="reg-password" className="mb-1 block text-xs font-bold text-slate-700">
                {t.auth.passwordLabel}
              </label>
              <input
                id="reg-password"
                type="password"
                autoComplete="new-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder={t.auth.passwordPlaceholderMin}
                className="mm-input"
              />
              {errors.password && <p className="mt-1 text-xs text-red-600">{errors.password}</p>}
            </div>

            <button type="submit" disabled={submitting} className="mm-btn-primary w-full">
              {submitting ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  <span>{t.auth.creatingAccount}</span>
                </>
              ) : (
                <span>{t.auth.createAccountBtn}</span>
              )}
            </button>
          </form>

          <p className="mt-5 text-center text-sm text-slate-600">
            {t.auth.alreadyRegistered}{' '}
            <Link to={ROUTES.PUBLIC.LOGIN} className="font-bold text-forest hover:underline">
              {t.auth.signInHere}
            </Link>
          </p>
        </div>
      </main>

      <Footer />
    </div>
  );
};
