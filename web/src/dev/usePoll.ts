import { useEffect, useRef, useState } from "react";

export type Poll<T> = { data: T | null; error: string | null; updated: Date | null };

/** Calls `load` now and then every `everyMs` (re-read each time, so a caller can slow down). Keeps the last
 * good answer on screen when a request fails, and ignores answers for an older `key`. */
export function usePoll<T>(load: () => Promise<T>, key: string, everyMs: (data: T | null) => number): Poll<T> {
  const [poll, setPoll] = useState<Poll<T>>({ data: null, error: null, updated: null });
  const latest = useRef<T | null>(null);
  useEffect(() => {
    let live = true;
    let timer: ReturnType<typeof setTimeout>;
    latest.current = null;
    setPoll({ data: null, error: null, updated: null });
    const tick = async () => {
      try {
        const data = await load();
        if (!live) return;
        latest.current = data;
        setPoll({ data, error: null, updated: new Date() });
      } catch (error) {
        if (!live) return;
        setPoll((p) => ({ ...p, error: error instanceof Error ? error.message : String(error) }));
      }
      if (live) timer = setTimeout(tick, everyMs(latest.current));
    };
    void tick();
    return () => {
      live = false;
      clearTimeout(timer);
    };
    // `load` and `everyMs` are new functions each render; `key` says when the request changes.
  }, [key]);
  return poll;
}
