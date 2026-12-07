import React from 'react';
import { Link } from 'react-router-dom';
import { Sprout } from 'lucide-react';
import { useLanguage } from '../../context/LanguageContext';
import { ROUTES } from '../../routes/routeConfig';

export const Footer: React.FC = () => {
  const { t } = useLanguage();

  return (
    <footer className="border-t border-forest-100 bg-forest-900 text-forest-100">
      <div className="mx-auto max-w-7xl px-4 py-10 sm:px-6 lg:px-8">
        <div className="grid grid-cols-1 gap-8 md:grid-cols-4">
          <div className="md:col-span-2">
            <div className="flex items-center gap-2.5">
              <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-leaf text-white">
                <Sprout className="h-5 w-5" />
              </div>
              <span className="text-lg font-extrabold text-white">{t.brandName}</span>
            </div>
            <p className="mt-3 max-w-md text-sm text-forest-200">
              {t.brandTagline}. Built as a responsive React + TypeScript web application prepared for PWA and Capacitor Android APK delivery.
            </p>
            <p className="mt-3 inline-block rounded-lg border border-gold/40 bg-forest-800 px-3 py-1 text-xs font-semibold text-gold-300">
              {t.landing.aiLanguages}
            </p>
          </div>

          <div>
            <h3 className="text-xs font-bold uppercase tracking-wider text-gold-300">Accounts</h3>
            <ul className="mt-3 space-y-2 text-sm">
              <li>
                <Link to={`${ROUTES.PUBLIC.REGISTER}?role=farmer`} className="hover:text-white">
                  {t.nav.farmerWorkspace}
                </Link>
              </li>
              <li>
                <Link to={`${ROUTES.PUBLIC.REGISTER}?role=buyer`} className="hover:text-white">
                  {t.nav.buyerWorkspace}
                </Link>
              </li>
              <li>
                <Link to={ROUTES.PUBLIC.LOGIN} className="hover:text-white">
                  {t.nav.adminWorkspace} ({t.nav.login})
                </Link>
              </li>
            </ul>
          </div>

          <div>
            <h3 className="text-xs font-bold uppercase tracking-wider text-gold-300">Platform</h3>
            <ul className="mt-3 space-y-2 text-sm">
              <li>
                <Link to={ROUTES.PUBLIC.LANDING} className="hover:text-white">
                  {t.nav.home}
                </Link>
              </li>
              <li>
                <Link to={ROUTES.PUBLIC.LOGIN} className="hover:text-white">
                  {t.nav.login}
                </Link>
              </li>
              <li>
                <Link to={ROUTES.PUBLIC.REGISTER} className="hover:text-white">
                  {t.nav.register}
                </Link>
              </li>
            </ul>
          </div>
        </div>

        <div className="mt-8 flex flex-col items-start justify-between gap-2 border-t border-forest-800 pt-6 text-xs text-forest-300 sm:flex-row sm:items-center">
          <p>© {new Date().getFullYear()} MandiMitra. Phase 1 Frontend Foundation.</p>
          <p>Sample data displayed in Phase 1 is explicitly labeled DEMO DATA.</p>
        </div>
      </div>
    </footer>
  );
};
