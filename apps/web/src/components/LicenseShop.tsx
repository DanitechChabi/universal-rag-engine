// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router";
import { api, del, post } from "../api";
import { leave } from "../visite";
import { t } from "../i18n";

/**
 * Achat en ligne de la licence (ADR-0079). La boutique Archivexa encaisse par SasPay ; au retour, la
 * licence est vérifiée et activée toute seule. Touche propre : « des jours qui se suivent » — la
 * nouvelle période commence le lendemain de l'échéance en cours, et le reçu montre les dates exactes
 * et le calcul avant de payer.
 */

const s = t.admin.shop;
export const SHOP_SITE = "https://ragoria.vercel.app/acheter/";

type ShopStatus = {
  enabled: boolean;
  active_users: number;
  next_start: string | null;
  pending: Order | null;
};
type Order = { commande: string; utilisateurs: number; mois: number; montant: number; devise: string; debut: string | null; fin: string | null };
type Price = { open: boolean; price_per_user_month: number | null; currency: string; durations: number[]; max_users: number | null; sandbox: boolean };
type Check = { status: "none" | "pending" | "activated" | "expired" | "cancelled"; checkout_url?: string | null; expires_at?: string; max_users?: number };

const today = () => new Date().toISOString().slice(0, 10);

/** Même calcul que la boutique (site/api/_boutique.js, finPeriode). */
export function periodEnd(start: string, months: number): string {
  const d = new Date(`${start}T00:00:00Z`);
  const target = new Date(Date.UTC(d.getUTCFullYear(), d.getUTCMonth() + months, 1));
  const last = new Date(Date.UTC(target.getUTCFullYear(), target.getUTCMonth() + 1, 0)).getUTCDate();
  target.setUTCDate(Math.min(d.getUTCDate(), last));
  target.setUTCDate(target.getUTCDate() - 1);
  return target.toISOString().slice(0, 10);
}

export const day = (iso: string | null | undefined) =>
  iso ? new Date(`${iso.slice(0, 10)}T00:00:00Z`).toLocaleDateString("fr-FR", { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" }) : "—";
export const money = (n: number, currency = "XOF") => `${new Intl.NumberFormat("fr-FR").format(n)} ${currency === "XOF" ? "FCFA" : currency}`;

export function LicenseShop({ maxUsers }: { maxUsers: number | null }) {
  const qc = useQueryClient();
  const [params, setParams] = useSearchParams();
  const returning = params.get("paiement") === "1";
  const status = useQuery({ queryKey: ["license-shop"], queryFn: () => api<ShopStatus>("/admin/license/shop") });
  const [open, setOpen] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<Check | null>(null);
  const tries = useRef(0);

  const check = useMutation({
    mutationFn: () => post<Check>("/admin/license/shop/check"),
    onSuccess: (r) => {
      setResult(r);
      if (r.status !== "pending") {
        void qc.invalidateQueries({ queryKey: ["license"] });
        void qc.invalidateQueries({ queryKey: ["license-shop"] });
      }
    },
    onError: (e: Error) => setError(e.message),
  });

  // Retour de SasPay (ou commande laissée en cours) : on vérifie, puis toutes les 4 s pendant 2 min
  // si l'on revient tout juste de la page de paiement (la confirmation de l'opérateur peut tarder).
  const pending = status.data?.pending;
  const { mutate, isPending } = check;
  useEffect(() => {
    if (!pending || isPending) return;
    if (result && result.status !== "pending") return;
    if (!result) {
      mutate();
      return;
    }
    if (!returning || tries.current >= 30) return;
    const id = window.setTimeout(() => {
      tries.current += 1;
      mutate();
    }, 4000);
    return () => window.clearTimeout(id);
  }, [pending, result, returning, isPending, mutate]);

  const forget = useMutation({
    mutationFn: () => del("/admin/license/shop/order"),
    onSuccess: () => {
      setResult(null);
      void qc.invalidateQueries({ queryKey: ["license-shop"] });
    },
  });

  const d = status.data;
  if (!d) return null;

  if (!d.enabled) {
    return (
      <section id="reglage-acheter-licence" className="card card-pad stack shop">
        <h2>{s.title}</h2>
        <p className="small muted">{s.offline}</p>
        <a className="btn" href={SHOP_SITE} target="_blank" rel="noopener noreferrer">
          {s.toSite}
        </a>
      </section>
    );
  }

  if (result?.status === "activated") {
    return (
      <section id="reglage-acheter-licence" className="card card-pad stack shop shop-done" role="status">
        <h2>{s.doneTitle}</h2>
        <p>{s.done(result.max_users ?? 0, day(result.expires_at))}</p>
        {returning && (
          <button className="btn" type="button" onClick={() => setParams({ onglet: "licence" })}>
            {s.close}
          </button>
        )}
      </section>
    );
  }

  if (pending) {
    const waiting = check.isPending || (returning && tries.current < 30);
    return (
      <section id="reglage-acheter-licence" className="card card-pad stack shop" aria-live="polite">
        <h2>{s.pendingTitle}</h2>
        <p className="small">{s.pendingLine(pending.utilisateurs, pending.mois, money(pending.montant, pending.devise), day(pending.debut), day(pending.fin))}</p>
        <p className="small muted">{waiting ? s.checking : s.pendingHelp}</p>
        {error && <p className="alert alert-error small">{error}</p>}
        <div className="row-actions">
          {result?.checkout_url && (
            <a className="btn btn-primary" href={result.checkout_url}>
              {s.resume}
            </a>
          )}
          <button className="btn" type="button" disabled={check.isPending} onClick={() => check.mutate()}>
            {s.checkNow}
          </button>
          <button className="link-btn" type="button" disabled={forget.isPending} onClick={() => forget.mutate()}>
            {s.forget}
          </button>
        </div>
      </section>
    );
  }

  return (
    <section id="reglage-acheter-licence" className="card card-pad stack shop">
      <h2>{s.title}</h2>
      {result && result.status !== "none" && <p className="alert alert-warn small">{s.closed[result.status as "expired" | "cancelled"]}</p>}
      {open ? (
        <ShopForm status={d} maxUsers={maxUsers} onCancel={() => setOpen(false)} />
      ) : (
        <>
          <p className="small muted">{s.intro}</p>
          <button className="btn btn-primary" type="button" onClick={() => setOpen(true)}>
            {maxUsers ? s.renew : s.buy}
          </button>
        </>
      )}
    </section>
  );
}

function ShopForm({ status, maxUsers, onCancel }: { status: ShopStatus; maxUsers: number | null; onCancel: () => void }) {
  const price = useQuery({ queryKey: ["license-shop-price"], queryFn: () => api<Price>("/admin/license/shop/price"), staleTime: 60_000 });
  const [users, setUsers] = useState(Math.max(status.active_users, maxUsers ?? 0, 1));
  const [months, setMonths] = useState(12);
  const order = useMutation({
    mutationFn: () =>
      post<{ checkout_url: string }>("/admin/license/shop/order", {
        users,
        months,
        return_url: `${window.location.origin}/administration?onglet=licence&paiement=1`,
      }),
    onSuccess: (r) => leave(r.checkout_url),
  });

  if (price.isPending) return <p className="small muted">{s.loading}</p>;
  if (price.isError) return <p className="alert alert-error small">{price.error.message}</p>;
  const p = price.data;
  if (!p.open || !p.price_per_user_month) return <p className="small muted">{s.shopClosed}</p>;
  const durations = p.durations.length ? p.durations : [12];
  const m = durations.includes(months) ? months : durations[durations.length - 1];
  const start = status.next_start ?? today();
  const end = periodEnd(start, m);
  const total = p.price_per_user_month * users * m;
  const tooFew = users < status.active_users;

  return (
    <form
      className="stack shop-form"
      onSubmit={(e) => {
        e.preventDefault();
        if (!tooFew) order.mutate();
      }}
    >
      {p.sandbox && <p className="alert alert-warn small">{s.sandbox}</p>}
      <div className="shop-fields">
        <label className="field">
          <span>{s.users}</span>
          <input
            className="input"
            type="number"
            inputMode="numeric"
            min={status.active_users}
            max={p.max_users ?? 1000}
            value={users}
            onChange={(e) => setUsers(Math.max(1, Math.floor(Number(e.target.value) || 0)))}
            aria-describedby="shop-users-help"
          />
          <small id="shop-users-help" className={tooFew ? "field-error" : "muted"}>
            {tooFew ? s.tooFew(status.active_users) : s.activeNow(status.active_users)}
          </small>
        </label>
        <fieldset className="segmented-field shop-durations">
          <legend>{s.duration}</legend>
          <div className="segmented">
            {durations.map((x) => (
              <label key={x} className={x === m ? "is-on" : undefined}>
                <input type="radio" name="months" value={x} checked={x === m} onChange={() => setMonths(x)} />
                {s.months(x)}
              </label>
            ))}
          </div>
        </fieldset>
      </div>
      <div className="shop-receipt" aria-label={s.receipt}>
        <p className="shop-receipt-period">{s.period(day(start), day(end))}</p>
        {status.next_start && <p className="small muted">{s.continuity(day(status.next_start))}</p>}
        <p className="shop-receipt-calc">
          <span>{s.calc(users, m, money(p.price_per_user_month, p.currency))}</span>
          <strong>{money(total, p.currency)}</strong>
        </p>
        <p className="small muted">{s.how}</p>
      </div>
      {order.isError && <p className="alert alert-error small">{order.error.message}</p>}
      <div className="row-actions">
        <button className="btn btn-primary" type="submit" disabled={tooFew || order.isPending}>
          {order.isPending ? s.redirecting : s.pay(money(total, p.currency))}
        </button>
        <button className="link-btn" type="button" onClick={onCancel}>
          {s.cancel}
        </button>
      </div>
    </form>
  );
}
