// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
// Dépôt de documents fermé : jamais d'impasse. L'administrateur l'ouvre d'un geste, les autres savent à qui
// s'adresser.
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router";
import { ApiError, put } from "../api";
import { ORG_ADMIN, useAuth } from "../auth";
import { t } from "../i18n";
import { type MyDocumentsData } from "../pages/MyDocuments";

const m = t.myDocuments;

export function OpenUploads({ limits }: { limits: Pick<MyDocumentsData, "max_documents" | "max_size_mb" | "available"> }) {
  const { can, me } = useAuth();
  const qc = useQueryClient();
  const open = useMutation({
    mutationFn: () =>
      put("/admin/settings/uploads", { enabled: true, max_documents: limits.max_documents, max_size_mb: limits.max_size_mb }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["my-documents"] }),
  });
  if (limits.available === false)
    return (
      <div className="open-uploads">
        <p>{m.unavailable}</p>
        {can(...ORG_ADMIN) ? (
          <>
            <p className="muted">{m.unavailableAdmin}</p>
            <Link className="btn btn-primary" to="/connecteurs">
              {m.unavailableAction}
            </Link>
          </>
        ) : (
          <p className="muted">{m.unavailableUser}</p>
        )}
      </div>
    );
  if (!can(...ORG_ADMIN) || me?.demo) return <p className="muted">{m.closed}</p>;
  return (
    <div className="open-uploads">
      <p>{m.closedAdmin}</p>
      <button type="button" className="btn btn-primary" disabled={open.isPending} onClick={() => open.mutate()}>
        {m.openAction}
      </button>
      <p className="small muted">{m.openHint(limits.max_documents, limits.max_size_mb)}</p>
      {open.isError && (
        <div className="alert alert-error small" role="alert">
          {open.error instanceof ApiError ? open.error.message : t.assistant.actionFailed}
        </div>
      )}
    </div>
  );
}
