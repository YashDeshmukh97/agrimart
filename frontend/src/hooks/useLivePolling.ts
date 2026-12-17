import { useCallback, useEffect, useRef, useState } from 'react';

interface UseLivePollingOptions {
  intervalMs?: number;
  enabled?: boolean;
}

/**
 * Lightweight background polling hook that pauses when `document.hidden` is true
 * or `enabled` is false, prevents overlapping requests, and tracks last sync time.
 */
export function useLivePolling(
  callback: () => Promise<void> | void,
  { intervalMs = 20000, enabled = true }: UseLivePollingOptions = {}
) {
  const [lastUpdatedAt, setLastUpdatedAt] = useState<Date | null>(null);
  const [isSyncing, setIsSyncing] = useState(false);

  const callbackRef = useRef(callback);
  const inFlightRef = useRef(false);
  const lastRunMsRef = useRef<number>(Date.now());

  useEffect(() => {
    callbackRef.current = callback;
  }, [callback]);

  const triggerPoll = useCallback(async () => {
    if (!enabled || (typeof document !== 'undefined' && document.hidden) || inFlightRef.current) {
      return;
    }
    inFlightRef.current = true;
    setIsSyncing(true);
    try {
      await callbackRef.current();
      lastRunMsRef.current = Date.now();
      setLastUpdatedAt(new Date());
    } catch {
      // Background sync failures are non-blocking
    } finally {
      inFlightRef.current = false;
      setIsSyncing(false);
    }
  }, [enabled]);

  const markSynced = useCallback(() => {
    lastRunMsRef.current = Date.now();
    setLastUpdatedAt(new Date());
  }, []);

  useEffect(() => {
    if (!enabled) return;

    const timer = window.setInterval(() => {
      void triggerPoll();
    }, intervalMs);

    const handleVisibility = () => {
      if (!document.hidden && Date.now() - lastRunMsRef.current >= intervalMs) {
        void triggerPoll();
      }
    };

    document.addEventListener('visibilitychange', handleVisibility);
    return () => {
      window.clearInterval(timer);
      document.removeEventListener('visibilitychange', handleVisibility);
    };
  }, [enabled, intervalMs, triggerPoll]);

  return { lastUpdatedAt, isSyncing, markSynced };
}
