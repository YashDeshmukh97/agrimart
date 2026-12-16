import React from 'react';
import { useLanguage } from '../../context/LanguageContext';

interface SkeletonBlockProps {
  className?: string;
}

export const SkeletonBlock: React.FC<SkeletonBlockProps> = ({ className = 'h-4 w-full' }) => (
  <div className={`mm-skeleton rounded-lg ${className}`} aria-hidden="true" />
);

interface CardGridSkeletonProps {
  count?: number;
}

export const CardGridSkeleton: React.FC<CardGridSkeletonProps> = ({ count = 6 }) => {
  const { t } = useLanguage();
  return (
    <div
      className="grid grid-cols-1 gap-5 md:grid-cols-2 xl:grid-cols-3"
      aria-busy="true"
      aria-label={t.shared.loadingCards}
    >
      {Array.from({ length: count }).map((_, idx) => (
        <div key={idx} className="mm-card overflow-hidden p-5">
          <SkeletonBlock className="h-44 w-full rounded-xl" />
          <div className="mt-4 flex items-center justify-between gap-2">
            <SkeletonBlock className="h-5 w-1/2" />
            <SkeletonBlock className="h-5 w-16 rounded-full" />
          </div>
          <SkeletonBlock className="mt-2.5 h-3.5 w-2/3" />
          <SkeletonBlock className="mt-2 h-3.5 w-1/2" />
          <div className="mt-5 flex items-center justify-between border-t border-slate-100 pt-4">
            <div className="space-y-1.5">
              <SkeletonBlock className="h-3 w-16" />
              <SkeletonBlock className="h-5 w-24" />
            </div>
            <SkeletonBlock className="h-10 w-28 rounded-xl" />
          </div>
        </div>
      ))}
    </div>
  );
};

export const DashboardSkeleton: React.FC = () => {
  const { t } = useLanguage();
  return (
    <div className="space-y-6" aria-busy="true" aria-label={t.shared.loadingDashboard}>
      <SkeletonBlock className="h-32 w-full rounded-2xl" />
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {Array.from({ length: 4 }).map((_, idx) => (
          <div key={idx} className="mm-card p-5">
            <SkeletonBlock className="h-11 w-11 rounded-xl" />
            <SkeletonBlock className="mt-4 h-3 w-24" />
            <SkeletonBlock className="mt-2 h-7 w-20" />
            <SkeletonBlock className="mt-2 h-3 w-32" />
          </div>
        ))}
      </div>
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <div className="mm-card p-5 lg:col-span-7">
          <SkeletonBlock className="h-5 w-40" />
          <SkeletonBlock className="mt-4 h-60 w-full rounded-xl" />
        </div>
        <div className="mm-card p-5 lg:col-span-5">
          <SkeletonBlock className="h-5 w-36" />
          <div className="mt-4 space-y-3">
            <SkeletonBlock className="h-14 w-full rounded-xl" />
            <SkeletonBlock className="h-14 w-full rounded-xl" />
            <SkeletonBlock className="h-14 w-full rounded-xl" />
          </div>
        </div>
      </div>
    </div>
  );
};
