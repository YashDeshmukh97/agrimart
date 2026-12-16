import React from 'react';
import { Link, NavLink, useNavigate } from 'react-router-dom';
import {
  BarChart3,
  Bot,
  Building2,
  CreditCard,
  FileSpreadsheet,
  Gavel,
  Home,
  LayoutDashboard,
  LogOut,
  PackageCheck,
  PlusCircle,
  ScrollText,
  ShieldCheck,
  ShoppingBag,
  Sprout,
  Store,
  TrendingUp,
  Truck,
  User,
  UserCheck,
  Users,
  X,
} from 'lucide-react';
import { useAuth } from '../../context/AuthContext';
import { useLanguage } from '../../context/LanguageContext';
import { ROLE_NAV_ITEMS, ROUTES } from '../../routes/routeConfig';
import { NavItem, UserRole } from '../../types';
import { formatStatusLabel } from '../../utils/formatters';
import { LanguageSwitcher } from '../ui/LanguageSwitcher';

const ICONS: Record<NavItem['iconName'], React.ComponentType<{ className?: string }>> = {
  LayoutDashboard,
  Sprout,
  PlusCircle,
  Store,
  Users,
  ShoppingBag,
  TrendingUp,
  Bot,
  User,
  Gavel,
  ShieldCheck,
  BarChart3,
  PackageCheck,
  Truck,
  UserCheck,
  Building2,
  CreditCard,
  ScrollText,
  FileSpreadsheet,
};

interface SidebarProps {
  role: UserRole;
  mobileOpen: boolean;
  onCloseMobile: () => void;
}

export const Sidebar: React.FC<SidebarProps> = ({ role, mobileOpen, onCloseMobile }) => {
  const { t, language } = useLanguage();
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const navItems = ROLE_NAV_ITEMS[role];

  const roleTitle =
    role === 'farmer'
      ? t.nav.farmerWorkspace
      : role === 'buyer'
        ? t.nav.buyerWorkspace
        : role === 'transporter'
          ? t.nav.transporterWorkspace
          : t.nav.adminWorkspace;

  const handleLogout = async () => {
    await logout();
    onCloseMobile();
    navigate(ROUTES.PUBLIC.LOGIN, { replace: true });
  };

  const renderNavLinks = () => (
    <div className="flex h-full flex-col justify-between">
      <div>
        <div className="mb-4 rounded-xl bg-forest-800/80 px-3.5 py-3 text-white">
          <p className="text-[11px] font-semibold uppercase tracking-wider text-gold-300">
            {roleTitle}
          </p>
          <p className="mt-0.5 truncate text-sm font-bold">{user?.full_name ?? roleTitle}</p>
          {user && (
            <p className="mt-1 text-[11px] text-forest-200">
              {user.district}, {user.state} • {formatStatusLabel(user.verification_status, language)}
            </p>
          )}
        </div>

        <nav className="space-y-1" aria-label={`${roleTitle} ${t.shared.sidebarNavigation}`}>
          {navItems.map((item) => {
            const Icon = ICONS[item.iconName];
            const translatedLabel =
              t.nav[item.labelKey as keyof typeof t.nav] ?? item.fallbackLabel;

            return (
              <NavLink
                key={item.path}
                to={item.path}
                end
                onClick={onCloseMobile}
                className={({ isActive }) =>
                  `flex min-h-[44px] items-center gap-3 rounded-xl px-3.5 py-2.5 text-sm font-semibold transition ${
                    isActive
                      ? 'bg-gold text-forest-900 shadow-sm'
                      : 'text-forest-100 hover:bg-forest-600/60 hover:text-white'
                  }`
                }
              >
                <Icon className="h-4 w-4 shrink-0" />
                <span>{translatedLabel}</span>
              </NavLink>
            );
          })}
        </nav>
      </div>

      <div className="mt-6 space-y-2.5 border-t border-forest-600/60 pt-4">
        <div className="sm:hidden">
          <LanguageSwitcher compact />
        </div>
        <Link
          to={ROUTES.PUBLIC.LANDING}
          onClick={onCloseMobile}
          className="flex min-h-[42px] items-center gap-2 rounded-xl border border-forest-500/70 px-3.5 py-2 text-xs font-semibold text-forest-100 transition hover:bg-forest-600 hover:text-white"
        >
          <Home className="h-4 w-4" />
          <span>{t.common.backToLanding}</span>
        </Link>
        <button
          type="button"
          onClick={handleLogout}
          className="flex min-h-[42px] w-full items-center gap-2 rounded-xl bg-forest-800 px-3.5 py-2 text-xs font-bold text-gold-200 transition hover:bg-forest-900 hover:text-white"
        >
          <LogOut className="h-4 w-4" />
          <span>{t.shared.signOut}</span>
        </button>
      </div>
    </div>
  );

  return (
    <>
      <aside className="hidden w-64 shrink-0 bg-forest px-4 py-6 lg:block">
        {renderNavLinks()}
      </aside>

      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden" role="dialog" aria-modal="true">
          <div className="fixed inset-0 bg-slate-950/50" onClick={onCloseMobile} />
          <aside className="relative z-10 flex w-72 max-w-[85vw] flex-col bg-forest px-4 py-5 shadow-elevated">
            <div className="mb-4 flex items-center justify-between">
              <span className="text-base font-extrabold text-white">{t.brandName}</span>
              <button
                type="button"
                onClick={onCloseMobile}
                aria-label={t.shared.closeSidebar}
                className="flex h-9 w-9 items-center justify-center rounded-xl text-forest-100 hover:bg-forest-600"
              >
                <X className="h-5 w-5" />
              </button>
            </div>
            <div className="flex-1 overflow-y-auto">{renderNavLinks()}</div>
          </aside>
        </div>
      )}
    </>
  );
};
