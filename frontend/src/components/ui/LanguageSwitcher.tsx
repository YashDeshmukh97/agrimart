import React from 'react';
import { Globe } from 'lucide-react';
import { useLanguage } from '../../context/LanguageContext';
import { LanguageCode } from '../../types';

const LANGUAGES: { code: LanguageCode; label: string }[] = [
  { code: 'en', label: 'English' },
  { code: 'hi', label: 'हिन्दी' },
  { code: 'mr', label: 'मराठी' },
];

interface LanguageSwitcherProps {
  compact?: boolean;
}

export const LanguageSwitcher: React.FC<LanguageSwitcherProps> = ({ compact = false }) => {
  const { language, setLanguage, t } = useLanguage();

  return (
    <div className="inline-flex items-center gap-1.5 rounded-xl border border-forest-200 bg-white p-1 shadow-sm">
      {!compact && <Globe className="ml-1.5 h-4 w-4 text-forest-600" aria-hidden="true" />}
      <div className="flex items-center gap-0.5" role="group" aria-label={t.shared.languageSwitcher}>
        {LANGUAGES.map((lang) => {
          const active = language === lang.code;
          return (
            <button
              key={lang.code}
              type="button"
              onClick={() => setLanguage(lang.code)}
              aria-pressed={active}
              className={`min-h-[34px] rounded-lg px-2.5 py-1 text-xs font-semibold transition ${
                active
                  ? 'bg-forest text-white shadow-sm'
                  : 'text-slate-600 hover:bg-forest-50 hover:text-forest'
              }`}
            >
              {lang.label}
            </button>
          );
        })}
      </div>
    </div>
  );
};
