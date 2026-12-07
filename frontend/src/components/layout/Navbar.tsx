import React, { useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { LogOut, Menu, Sprout, X } from 'lucide-react';
import { useAuth } from '../../context/AuthContext';
import { useLanguage } from '../../context/LanguageContext';
import { getRoleDashboardPath, getRoleProfilePath, ROUTES } from '../../routes/routeConfig';
import { UserRole } from '../../types';
import { formatStatusLabel, getStatusBadgeStyle } from '../../utils/formatters';
import { LanguageSwitcher } from '../ui/LanguageSwitcher';
import { NotificationBell } from '../ui/NotificationBell';

interface NavbarProps {
  variant?: 'public' | 'dashboard';
  activeRole?: UserRole;
  onOpenMobileSidebar?: () => void;
}

export const Navbar: React.FC<NavbarProps> = ({
  variant = 'public',
  activeRole,
  onOpenMobileSidebar,
}) => {
  const { t } = useLanguage();
  const { user, isAuthenticated, logout } = useAuth();
  const location = useLocation();
  const navigate = useNavigate();
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  const isPublic = variant === 'public';

  const handleSignOut = async () => {
    await logout();
    setMobileMenuOpen(false);
    navigate(ROUTES.PUBLIC.LOGIN, { replace: true });
  };

  return (
    <header className="sticky top-0 z-40 border-b border-forest-100 bg-white/95 backdrop-blur-md">
      <div className="mx-auto flex h-16 max-w-7xl items-center justify-between gap-3 px-4 sm:px-6 lg:px-8">
        <div className="flex items-center gap-3">
          {!isPublic && onOpenMobileSidebar && (
            <button
              type="button"
              onClick={onOpenMobileSidebar}
              aria-label="Open navigation menu"
              className="flex h-10 w-10 items-center justify-center rounded-xl border border-forest-200 text-forest hover:bg-forest-50 lg:hidden"
            >
              <Menu className="h-5 w-5" />
            </button>
          )}

          <Link to={ROUTES.PUBLIC.LANDING} className="flex items-center gap-2.5">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-forest text-gold shadow-sm">
              <Sprout className="h-5 w-5" />
            </div>
            <div>
              <span className="block text-base font-extrabold tracking-tight text-forest-900 sm:text-lg">
                {t.brandName}
              </span>
              <span className="hidden text-[11px] font-medium text-leaf-700 sm:block">
                {t.brandTagline}
              </span>
            </div>
          </Link>
        </div>

        {isPublic ? (
          <nav className="hidden items-center gap-6 lg:flex" aria-label="Main navigation">
            <Link
              to={`${ROUTES.PUBLIC.REGISTER}?role=farmer`}
              className="text-sm font-semibold text-slate-700 transition hover:text-forest"
            >
              {t.nav.farmerWorkspace}
            </Link>
            <Link
              to={`${ROUTES.PUBLIC.REGISTER}?role=buyer`}
              className="text-sm font-semibold text-slate-700 transition hover:text-forest"
            >
              {t.nav.buyerWorkspace}
            </Link>
            {isAuthenticated && user && (
              <Link
                to={getRoleDashboardPath(user.role)}
                className="text-sm font-bold text-forest transition hover:underline"
              >
                {t.nav.dashboard}
              </Link>
            )}
          </nav>
        ) : (
          <div className="hidden items-center gap-3 lg:flex">
            {user && (
              <Link
                to={getRoleProfilePath(user.role)}
                className="flex items-center gap-2 rounded-xl border border-forest-100 bg-offwhite px-3 py-1.5 text-xs transition hover:border-forest-200"
              >
                <span className="font-bold text-forest-900">{user.full_name}</span>
                <span className="rounded-md bg-forest px-2 py-0.5 text-[10px] font-bold uppercase text-white">
                  {activeRole ?? user.role}
                </span>
                <span
                  className={`rounded-full border px-2 py-0.5 text-[10px] font-bold ${getStatusBadgeStyle(user.verification_status)}`}
                >
                  {formatStatusLabel(user.verification_status)}
                </span>
              </Link>
            )}
          </div>
        )}

        <div className="flex shrink-0 items-center gap-2.5">
          {!isPublic && user && <NotificationBell role={activeRole ?? user.role} />}
          <div className="hidden sm:block">
            <LanguageSwitcher compact />
          </div>

          {isPublic ? (
            isAuthenticated && user ? (
              <div className="hidden items-center gap-2 lg:flex">
                <Link to={getRoleDashboardPath(user.role)} className="mm-btn-primary px-4 py-2">
                  {t.nav.dashboard}
                </Link>
                <button
                  type="button"
                  onClick={handleSignOut}
                  className="mm-btn-secondary px-3 py-2 text-xs"
                >
                  <LogOut className="h-4 w-4" />
                  <span>Sign Out</span>
                </button>
              </div>
            ) : (
              <div className="hidden items-center gap-2 lg:flex">
                <Link
                  to={ROUTES.PUBLIC.LOGIN}
                  className={`mm-btn-secondary px-4 py-2 ${
                    location.pathname === ROUTES.PUBLIC.LOGIN ? 'bg-forest-50' : ''
                  }`}
                >
                  {t.nav.login}
                </Link>
                <Link to={ROUTES.PUBLIC.REGISTER} className="mm-btn-primary px-4 py-2">
                  {t.nav.register}
                </Link>
              </div>
            )
          ) : (
            <button
              type="button"
              onClick={handleSignOut}
              className="hidden min-h-[40px] items-center gap-1.5 rounded-xl border border-forest-200 bg-white px-3 py-1.5 text-xs font-bold text-forest transition hover:bg-forest-50 lg:inline-flex"
            >
              <LogOut className="h-3.5 w-3.5" />
              <span>Sign Out</span>
            </button>
          )}

          {isPublic && (
            <button
              type="button"
              onClick={() => setMobileMenuOpen((prev) => !prev)}
              aria-label="Toggle public menu"
              aria-expanded={mobileMenuOpen}
              className="flex h-10 w-10 items-center justify-center rounded-xl border border-forest-200 text-forest hover:bg-forest-50 lg:hidden"
            >
              {mobileMenuOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
            </button>
          )}
        </div>
      </div>

      {isPublic && mobileMenuOpen && (
        <div className="border-t border-forest-100 bg-white px-4 py-4 lg:hidden">
          <div className="mb-3 flex justify-start">
            <LanguageSwitcher compact />
          </div>
          <div className="flex flex-col gap-2">
            <Link
              to={`${ROUTES.PUBLIC.REGISTER}?role=farmer`}
              onClick={() => setMobileMenuOpen(false)}
              className="rounded-xl px-3 py-2.5 text-sm font-semibold text-slate-700 hover:bg-forest-50"
            >
              {t.nav.farmerWorkspace}
            </Link>
            <Link
              to={`${ROUTES.PUBLIC.REGISTER}?role=buyer`}
              onClick={() => setMobileMenuOpen(false)}
              className="rounded-xl px-3 py-2.5 text-sm font-semibold text-slate-700 hover:bg-forest-50"
            >
              {t.nav.buyerWorkspace}
            </Link>
            {isAuthenticated && user ? (
              <div className="mt-2 grid grid-cols-2 gap-2">
                <Link
                  to={getRoleDashboardPath(user.role)}
                  onClick={() => setMobileMenuOpen(false)}
                  className="mm-btn-primary w-full"
                >
                  {t.nav.dashboard}
                </Link>
                <button
                  type="button"
                  onClick={handleSignOut}
                  className="mm-btn-secondary w-full"
                >
                  Sign Out
                </button>
              </div>
            ) : (
              <div className="mt-2 grid grid-cols-2 gap-2">
                <Link
                  to={ROUTES.PUBLIC.LOGIN}
                  onClick={() => setMobileMenuOpen(false)}
                  className="mm-btn-secondary w-full"
                >
                  {t.nav.login}
                </Link>
                <Link
                  to={ROUTES.PUBLIC.REGISTER}
                  onClick={() => setMobileMenuOpen(false)}
                  className="mm-btn-primary w-full"
                >
                  {t.nav.register}
                </Link>
              </div>
            )}
          </div>
        </div>
      )}
    </header>
  );
};
