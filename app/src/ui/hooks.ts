import { useCallback, useEffect, useRef, useState } from "react";

/** Global "something is loading" signal: the top-bar line shows while any read is pending. */
export const loading = (() => {
  let n = 0;
  const subs = new Set<(v: boolean) => void>();
  const emit = (was: boolean) => { const now = n > 0; if (now !== was) subs.forEach((f) => f(now)); };
  return {
    active: () => n > 0,
    start() { let open = true; const was = n > 0; n++; emit(was);
      return () => { if (!open) return; open = false; const w = n > 0; n = Math.max(0, n - 1); emit(w); }; },
    subscribe(f: (v: boolean) => void) { subs.add(f); return () => { subs.delete(f); }; },
  };
})();

export function useLoading(): boolean {
  const [v, setV] = useState(loading.active());
  useEffect(() => loading.subscribe(setV), []);
  return v;
}

/** Run an async read; re-run on deps or reload(). Ignores stale results. */
export function useAsync<T>(fn: () => Promise<T>, deps: unknown[]) {
  const [state, setState] = useState<{ data?: T; error?: string; loading: boolean }>({ loading: true });
  const seq = useRef(0);
  const run = useCallback(() => {
    const id = ++seq.current;
    setState((s) => ({ ...s, loading: true, error: undefined }));
    const end = loading.start();
    fn().then((data) => id === seq.current && setState({ data, loading: false }))
        .catch((e) => id === seq.current && setState({ error: String(e?.message ?? e), loading: false }))
        .finally(end);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);
  useEffect(run, [run]);
  return { ...state, reload: run };
}

/** A button action with busy / error / done states. */
export function useAction() {
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);
  const run = async (label: string, f: () => Promise<string | void>) => {
    setBusy(label); setError(null); setDone(null);
    try { const msg = await f(); if (msg) setDone(msg); } catch (e: any) { setError(String(e?.message ?? e).replace(/^Error:\s*/, "")); }
    finally { setBusy(null); }
  };
  return { busy, error, done, run, clear: () => { setError(null); setDone(null); } };
}
