import React, { useState } from 'react';
import { FlaskConical } from 'lucide-react';
import { useLanguage } from '../../context/LanguageContext';
import { UserRole } from '../../types';
import { Footer } from './Footer';
import { Navbar } from './Navbar';
import { Sidebar } from './Sidebar';

interface DashboardLayoutProps {
  role: UserRole;
  children: React.ReactNode;
}

export const DashboardLayout: React.FC<DashboardLayoutProps> = ({ role, children }) => {
  const [mobileSidebarOpen, setMobileSidebarOpen] = useState(false);
  const { t } = useLanguage();

  return (
    <div className="flex min-h-screen flex-col overflow-x-hidden bg-offwhite">
      <Navbar
        variant="dashboard"
        activeRole={role}
        onOpenMobileSidebar={() => setMobileSidebarOpen(true)}
      />

      <div className="flex flex-1">
        <Sidebar
          role={role}
          mobileOpen={mobileSidebarOpen}
          onCloseMobile={() => setMobileSidebarOpen(false)}
        />

        <div className="flex min-w-0 flex-1 flex-col">
          <div className="border-b border-gold-300/70 bg-gold-50 px-4 py-2.5 sm:px-6 lg:px-8">
            <div className="mx-auto flex max-w-7xl items-center gap-2 text-xs font-semibold text-gold-700">
              <FlaskConical className="h-4 w-4 shrink-0" />
              <span>{t.common.demoBanner}</span>
            </div>
          </div>

          <main className="mx-auto w-full max-w-7xl flex-1 overflow-x-hidden px-4 py-6 sm:px-6 lg:px-8">
            {children}
          </main>

          <Footer />
        </div>
      </div>
    </div>
  );
};
