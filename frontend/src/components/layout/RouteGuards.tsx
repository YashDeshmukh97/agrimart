import React from 'react';
import { Link, Navigate, Outlet, useLocation } from 'react-router-dom';
import { ShieldAlert } from 'lucide-react';
import { useAuth } from '../../context/AuthContext';
import { useLanguage } from '../../context/LanguageContext';
import { getRoleDashboardPath, ROUTES } from '../../routes/routeConfig';
import { UserRole } from '../../types';
import { LoadingSpinner } from '../ui/LoadingSpinner';

export const ProtectedRoute: React.FC = () => {
  const { isAuthenticated, isBootstrapping } = useAuth();
  const { t } = useLanguage();
  const location = useLocation();

  if (isBootstrapping) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-offwhite">
        <LoadingSpinner size="lg" label={t.errors.verifyingSession} />
      </div>
    );
  }

  if (!isAuthenticated) {
    return <Navigate to={ROUTES.PUBLIC.LOGIN} replace state={{ from: location }} />;
  }

  return <Outlet />;
};

interface RoleGuardProps {
  allowedRoles: UserRole[];
}

export const RoleGuard: React.FC<RoleGuardProps> = ({ allowedRoles }) => {
  const { user, isBootstrapping } = useAuth();
  const { t } = useLanguage();

  if (isBootstrapping) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-offwhite">
        <LoadingSpinner size="lg" />
      </div>
    );
  }

  if (!user) {
    return <Navigate to={ROUTES.PUBLIC.LOGIN} replace />;
  }

  if (!allowedRoles.includes(user.role)) {
    const homePath = getRoleDashboardPath(user.role);
    const roleLabel =
      user.role === 'farmer'
        ? t.auth.roleFarmer
        : user.role === 'buyer'
          ? t.auth.roleBuyer
          : user.role === 'transporter'
            ? t.shared.roleTransporter
            : t.shared.roleAdmin;
    return (
      <div className="flex min-h-screen items-center justify-center bg-offwhite px-4">
        <div className="mm-card max-w-md p-8 text-center">
          <div className="mx-auto mb-4 flex h-14 w-14 items-center justify-center rounded-2xl bg-red-50 text-red-600">
            <ShieldAlert className="h-7 w-7" />
          </div>
          <h1 className="text-xl font-extrabold text-forest-900">{t.errors.accessRestricted}</h1>
          <p className="mt-2 text-sm text-slate-600">
            {t.errors.accessRestrictedPrefix}
            <strong className="uppercase">{roleLabel}</strong>
            {t.errors.accessRestrictedSuffix}
          </p>
          <Link to={homePath} className="mm-btn-primary mt-6 w-full">
            {t.errors.goToDashboardPrefix}
            {roleLabel}
            {t.errors.goToDashboardSuffix}
          </Link>
        </div>
      </div>
    );
  }

  return <Outlet />;
};

export const PublicOnlyRoute: React.FC = () => {
  const { user, isAuthenticated, isBootstrapping } = useAuth();

  if (isBootstrapping) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-offwhite">
        <LoadingSpinner size="lg" />
      </div>
    );
  }

  if (isAuthenticated && user) {
    return <Navigate to={getRoleDashboardPath(user.role)} replace />;
  }

  return <Outlet />;
};
