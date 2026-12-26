// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
import { useEffect, useState } from "react";

/** Message bref qui disparaît seul. Le minuteur n'efface que le message qu'il a vu naître : un nouveau message qui
 * arrive au même instant reste affiché. */
export function useToast(ms: number) {
  const [toast, setToast] = useState<string | null>(null);
  useEffect(() => {
    if (!toast) return;
    const id = window.setTimeout(() => setToast((shown) => (shown === toast ? null : shown)), ms);
    return () => window.clearTimeout(id);
  }, [toast, ms]);
  return [toast, setToast] as const;
}
