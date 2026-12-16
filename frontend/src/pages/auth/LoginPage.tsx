import React, { useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { AlertCircle, Loader2, Lock, Phone } from 'lucide-react';
import { BrandMark } from '../../components/ui/BrandMark';
import { ApiError } from '../../api/client';
import { Footer } from '../../components/layout/Footer';
import { Navbar } from '../../components/layout/Navbar';
import { useAuth } from '../../context/AuthContext';
import { useLanguage } from '../../context/LanguageContext';
import { useToast } from '../../context/ToastContext';
import { getRoleDashboardPath, ROUTES } from '../../routes/routeConfig';

export const LoginPage: React.FC = () => {
  const { login } = useAuth();
  const { t } = useLanguage();
  const { showToast } = useToast();
  const navigate = useNavigate();
  const location = useLocation();

  const [identifier, setIdentifier] = useState('');
  const [password, setPassword] = useState('');
  const [errors, setErrors] = useState<{ identifier?: string; password?: string }>({});
  const [apiError, setApiError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (event: React.FormEvent) => {
    event.preventDefault();
    setApiError(null);
    const nextErrors: { identifier?: string; password?: string } = {};

    if (!identifier.trim()) {
      nextErrors.identifier = t.auth.errLoginIdentifier;
    }
    if (password.length < 8) {
      nextErrors.password = t.auth.errPassword;
    }

    setErrors(nextErrors);
    if (Object.keys(nextErrors).length > 0) return;

    setSubmitting(true);
    try {
      const user = await login({
        identifier: identifier.trim(),
        password,
      });
      showToast({
        type: 'success',
        title: `${t.auth.welcomeBack}, ${user.full_name}`,
        description: `${t.auth.signedInAs} ${user.role.toUpperCase()}.`,
      });
      const fromPath = (location.state as { from?: { pathname?: string } } | null)?.from?.pathname;
      const roleHome = getRoleDashboardPath(user.role);
      const target =
        fromPath && fromPath.startsWith(`/${user.role}`) ? fromPath : roleHome;
      navigate(target, { replace: true });
    } catch (err) {
      const message =
        err instanceof ApiError
          ? err.message
          : t.auth.signInFailed;
      setApiError(message);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="flex min-h-screen flex-col bg-offwhite">
      <Navbar variant="public" />

      <main className="mx-auto flex w-full max-w-md flex-1 flex-col justify-center px-4 py-12">
        <div className="mm-card p-7">
          <div className="mb-6 text-center">
            <BrandMark className="mx-auto mb-3 h-12 w-12" />
            <h1 className="text-2xl font-extrabold text-forest-900">{t.auth.loginTitle}</h1>
            <p className="mt-1 text-sm text-slate-600">
              {t.auth.loginSubtitle}
            </p>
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
              <label htmlFor="login-identifier" className="mb-1.5 block text-xs font-bold text-slate-700">
                {t.auth.identifierLabel}
              </label>
              <div className="relative">
                <Phone className="pointer-events-none absolute left-3.5 top-3.5 h-4 w-4 text-slate-400" />
                <input
                  id="login-identifier"
                  type="text"
                  autoComplete="username"
                  value={identifier}
                  onChange={(e) => setIdentifier(e.target.value)}
                  placeholder={t.auth.identifierPlaceholder}
                  className="mm-input pl-10"
                />
              </div>
              {errors.identifier && (
                <p className="mt-1 text-xs font-medium text-red-600">{errors.identifier}</p>
              )}
            </div>

            <div>
              <label htmlFor="login-password" className="mb-1.5 block text-xs font-bold text-slate-700">
                {t.auth.passwordLabel}
              </label>
              <div className="relative">
                <Lock className="pointer-events-none absolute left-3.5 top-3.5 h-4 w-4 text-slate-400" />
                <input
                  id="login-password"
                  type="password"
                  autoComplete="current-password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder={t.auth.passwordPlaceholder}
                  className="mm-input pl-10"
                />
              </div>
              {errors.password && (
                <p className="mt-1 text-xs font-medium text-red-600">{errors.password}</p>
              )}
            </div>

            <button type="submit" disabled={submitting} className="mm-btn-primary w-full">
              {submitting ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  <span>{t.auth.signingIn}</span>
                </>
              ) : (
                <span>{t.auth.signInBtn}</span>
              )}
            </button>
          </form>

          <p className="mt-5 text-center text-sm text-slate-600">
            {t.auth.newToBrand}{' '}
            <Link to={ROUTES.PUBLIC.REGISTER} className="font-bold text-forest hover:underline">
              {t.auth.createAccountLink}
            </Link>
          </p>
        </div>
      </main>

      <Footer />
    </div>
  );
};
