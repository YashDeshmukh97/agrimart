import React, { useEffect, useState } from 'react';
import { useLanguage } from '../../context/LanguageContext';

interface LiveSyncPillProps {
  lastUpdatedAt: Date | null;
  isSyncing?: boolean;
}

export const LiveSyncPill: React.FC<LiveSyncPillProps> = ({
  lastUpdatedAt,
  isSyncing = false,
}) => {
  const { t } = useLanguage();
  const [nowMs, setNowMs] = useState(() => Date.now());

  useEffect(() => {
    const timer = window.setInterval(() => {
      setNowMs(Date.now());
    }, 5000);
    return () => window.clearInterval(timer);
  }, []);

  let timeLabel: string = t.live.updatedJustNow;
  if (isSyncing) {
    timeLabel = t.live.syncing;
  } else if (lastUpdatedAt) {
    const diffSec = Math.max(0, Math.floor((nowMs - lastUpdatedAt.getTime()) / 1000));
    if (diffSec < 10) {
      timeLabel = t.live.updatedJustNow;
    } else if (diffSec < 60) {
      timeLabel = t.live.updatedSecondsAgo.replace('{s}', String(diffSec));
    } else {
      const diffMin = Math.floor(diffSec / 60);
      timeLabel = t.live.updatedMinutesAgo.replace('{m}', String(diffMin));
    }
  }

  return (
    <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-200 bg-emerald-50/90 px-2.5 py-1 text-[11px] font-semibold text-emerald-800">
      <span className="relative flex h-2 w-2" aria-hidden="true">
        <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-emerald-400 opacity-75" />
        <span className="relative inline-flex h-2 w-2 rounded-full bg-emerald-600" />
      </span>
      <span className="font-bold">{t.live.liveLabel}</span>
      <span className="text-emerald-700">• {timeLabel}</span>
    </span>
  );
};
