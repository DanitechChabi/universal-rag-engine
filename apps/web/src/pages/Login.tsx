// © 2026 Archivexa. Ragoria, logiciel propriétaire : copie et réutilisation interdites sans accord écrit. Voir LICENSE.
import { GitHubMark, GoogleMark } from "../components/BrandIcons";
import { LoginStory } from "../components/LoginStory";
import { LoginVideo } from "../components/LoginVideo";
import { useQuery } from "@tanstack/react-query";
import { useEffect, useState, type CSSProperties, type FormEvent } from "react";
import { Navigate, useLocation } from "react-router";
import { isAndroidApp } from "../android";
import { api, ApiError } from "../api";
import { ENTRY_FAILED, ENTRY_LOGIN, useAuth } from "../auth";
import { desktop, isDesktop } from "../desktop";
import { t } from "../i18n";
import { overrideStatusBar } from "../theme";

export function Login() {
  const { me, login } = useAuth();
  const location = useLocation();
  // Lien d'accès de la démonstration déjà utilisé ou expiré (ADR-0082) : identifiant prérempli, explication.
  const [entry] = useState(() => {
    const login = sessionStorage.getItem(ENTRY_LOGIN) ?? "";
    const failed = sessionStorage.getItem(ENTRY_FAILED) === "1";
    sessionStorage.removeItem(ENTRY_LOGIN);
    sessionStorage.removeItem(ENTRY_FAILED);
    return { login, failed };
  });
  const [error, setError] = useState<string | null>(entry.failed ? t.login.entryExpired : null);
  const [pending, setPending] = useState(false);
  // Lien reçu par courriel (ADR-0075) : « /connexion#recuperation=<identifiant>&code=<code> ». Le code voyage
  // après « # » : il n'atteint jamais le serveur ; on l'efface de l'adresse dès la lecture.
  const [prefill] = useState(() => {
    const h = new URLSearchParams(window.location.hash.slice(1));
    const who = h.get("recuperation");
    const code = h.get("code");
    if (!who || !code) return null;
    window.history.replaceState(null, "", window.location.pathname + window.location.search);
    return { login: who, code };
  });
  const [mode, setMode] = useState<"login" | "recover">(prefill ? "recover" : "login");
  const [notice, setNotice] = useState<string | null>(null);
  const [seal, setSeal] = useState<string | null>(null); // mot-sceau du courriel attendu
  const page = useQuery({
    queryKey: ["login-page"],
    queryFn: () =>
      api<{
        organization: string | null;
        recovery: { enabled: boolean; help: string | null };
        oauth?: string[];
        sso?: { label: string; required: boolean } | null;
        mail_reset?: boolean;
      }>("/auth/login-page"),
    retry: false,
  });
  const recovery = page.data?.recovery;
  // Google et GitHub refusent la connexion dans un affichage web intégré : identifiant et mot de passe
  // seulement dans l'application Android (ADR-0050).
  const providers = isAndroidApp() ? [] : (["google", "github"] as const).filter((p) => page.data?.oauth?.includes(p));
  useEffect(() => {
    // Sur téléphone, le haut de l'écran de connexion est le panneau sombre : la barre d'état le prolonge.
    if (window.matchMedia?.("(max-width: 900px)").matches) overrideStatusBar("#101010");
    return () => overrideStatusBar(null);
  }, []);
  const oauthError = new URLSearchParams(location.search).get("oauth");
  // Annuaire de l'organisation (ADR-0064) : proposé partout, y compris dans l'application Android,
  // car les annuaires d'entreprise acceptent l'affichage web intégré.
  const sso = page.data?.sso ?? null;
  const [showPassword, setShowPassword] = useState(false);
  const passwordHidden = !!sso?.required && !showPassword;

  if (me)
    return (
      <Navigate
        to={(location.state as { from?: string } | null)?.from ?? "/"}
        replace
      />
    );

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    setPending(true);
    setError(null);
    setNotice(null);
    try {
      await login(
        String(form.get("login") ?? ""),
        String(form.get("password") ?? ""),
      );
    } catch (err) {
      if (!(err instanceof ApiError) || err.status >= 500)
        setError(t.login.unavailable);
      else if (err.status === 423) setError(t.login.locked);
      else if (err.status === 429) setError(t.login.tooMany);
      else if (err.code === "auth.sso_required") setError(t.login.ssoRequired);
      else setError(t.login.invalid);
    } finally {
      setPending(false);
    }
  }

  async function askLink(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    setPending(true);
    setError(null);
    try {
      const r = await api<{ seal: string }>("/auth/forgot", {
        method: "POST",
        body: JSON.stringify({ login: form.get("login") }),
      });
      setSeal(r.seal);
    } catch (err) {
      if (err instanceof ApiError && err.status === 429) setError(t.login.tooMany);
      else setError(t.login.unavailable);
    } finally {
      setPending(false);
    }
  }

  async function submitRecovery(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    const password = String(form.get("new_password") ?? "");
    if (password !== String(form.get("confirm") ?? "")) {
      setError(t.login.mismatch);
      return;
    }
    setPending(true);
    setError(null);
    try {
      await api("/auth/reset-password", {
        method: "POST",
        body: JSON.stringify({
          login: form.get("login"),
          code: form.get("code"),
          new_password: password,
        }),
      });
      setMode("login");
      setNotice(t.login.resetDone);
    } catch (err) {
      if (!(err instanceof ApiError) || err.status >= 500)
        setError(t.login.unavailable);
      else if (err.status === 429) setError(t.login.tooMany);
      else if (err.status === 422) setError(err.message);
      else setError(t.login.resetInvalid);
    } finally {
      setPending(false);
    }
  }

  const brand = (
    <div className="brand">
      <div className="brand-text">
        <img className="brand-wordmark" src="/wordmark.svg" alt={t.product} width={132} height={39} />
        <div className="brand-tag">{page.data?.organization ?? t.productLong}</div>
      </div>
    </div>
  );
  const aside = (
    <aside className="login-aside">
      <LoginVideo />
      {brand}
      <div className="login-pitch">
        <h2>
          {t.login.pitchStart}
          <br />
          <em>{t.login.pitchEm}</em>
        </h2>
        <LoginStory />
      </div>
    </aside>
  );

  if (isDesktop()) {
    return (
      <main className="login-page">
        {aside}
        <div className="login-main">
          <DesktopLogin />
        </div>
      </main>
    );
  }

  if (mode === "recover") {
    return (
      <main className="login-page">
        {aside}
        <div className="login-main" key="recover">
        {page.data?.mail_reset && !prefill && (
          <form className="login-card mail-reset" onSubmit={askLink} aria-labelledby="mail-title">
            <h1 id="mail-title">{t.login.mailTitle}</h1>
            {seal ? (
              <div className="seal" role="status">
                <p>{t.login.mailSent}</p>
                <p className="seal-word" aria-label={t.login.sealLabel(seal)}>
                  {seal.split("").map((ch, i) => (
                    <span key={i} style={{ "--i": i } as CSSProperties}>
                      {ch}
                    </span>
                  ))}
                </p>
                <p className="small muted">{t.login.sealHelp}</p>
              </div>
            ) : (
              <>
                <p className="small muted">{t.login.mailHelp}</p>
                <div className="field">
                  <label htmlFor="m-login">{t.login.login}</label>
                  <input className="input" id="m-login" name="login" autoComplete="username" required autoFocus />
                </div>
                <button className="btn btn-primary" type="submit" disabled={pending}>
                  {t.login.mailSubmit}
                </button>
              </>
            )}
          </form>
        )}
        <form
          className="login-card"
          onSubmit={submitRecovery}
          aria-labelledby="recover-title"
        >
          <h1 id="recover-title">{prefill ? t.login.chooseTitle : page.data?.mail_reset ? t.login.codeTitle : t.login.recoveryTitle}</h1>
          <p className="small muted">
            {prefill ? t.login.chooseHelp : page.data?.mail_reset ? t.login.codeHelp : recovery?.help || t.login.recoveryHelp}
          </p>
          {error && (
            <div className="alert alert-error" role="alert">
              {error}
            </div>
          )}
          <div className="field">
            <label htmlFor="r-login">{t.login.login}</label>
            <input
              className="input"
              id="r-login"
              name="login"
              autoComplete="username"
              required
              autoFocus={!page.data?.mail_reset || !!prefill}
              defaultValue={prefill?.login}
              readOnly={!!prefill}
            />
          </div>
          <div className="field">
            <label htmlFor="r-code">{t.login.code}</label>
            <input
              className="input"
              id="r-code"
              name="code"
              autoComplete="one-time-code"
              required
              maxLength={40}
              defaultValue={prefill?.code}
            />
          </div>
          <div className="field">
            <label htmlFor="r-new">{t.login.newPassword}</label>
            <input
              className="input"
              id="r-new"
              name="new_password"
              type="password"
              autoComplete="new-password"
              required
              minLength={12}
            />
          </div>
          <div className="field">
            <label htmlFor="r-confirm">{t.login.confirmPassword}</label>
            <input
              className="input"
              id="r-confirm"
              name="confirm"
              type="password"
              autoComplete="new-password"
              required
              minLength={12}
            />
          </div>
          <button className="btn btn-primary" type="submit" disabled={pending}>
            {t.login.resetSubmit}
          </button>
          <button
            className="btn btn-ghost"
            type="button"
            onClick={() => {
              setMode("login");
              setError(null);
            }}
          >
            {t.login.back}
          </button>
        </form>
        </div>
      </main>
    );
  }

  return (
    <main className="login-page">
      {aside}
      <div className="login-main" key="login">
      <form
        className="login-card"
        onSubmit={submit}
        aria-labelledby="login-title"
      >
        <div>
          <h1 id="login-title">{t.login.title}</h1>
          <p className="muted small">{t.login.subtitle}</p>
        </div>
        {notice && (
          <div className="alert alert-ok" role="status">
            {notice}
          </div>
        )}
        {(error || (oauthError && t.login.oauthErrors[oauthError])) && (
          <div className="alert alert-error" role="alert">
            {error ?? t.login.oauthErrors[oauthError!]}
          </div>
        )}
        {(sso || providers.length > 0) && (
          <div className="oauth">
            {sso && (
              <a
                className={`btn oauth-btn${sso.required ? " btn-primary" : ""}`}
                href="/api/v1/auth/oauth/oidc/start"
                data-testid="sso-login"
              >
                <SsoMark />
                {t.login.continueWith(sso.label)}
              </a>
            )}
            {providers.map((p) => (
              <a key={p} className="btn oauth-btn" href={`/api/v1/auth/oauth/${p}/start`}>
                {p === "google" ? <GoogleMark /> : <GitHubMark />}
                {t.login.continueWith(p === "google" ? "Google" : "GitHub")}
              </a>
            ))}
            {!passwordHidden && (
              <div className="oauth-sep">
                <span>{t.login.or}</span>
              </div>
            )}
          </div>
        )}
        {passwordHidden ? (
          <button className="btn btn-ghost small" type="button" onClick={() => setShowPassword(true)}>
            {t.login.otherMethod}
          </button>
        ) : (
          <>
        <div className="field">
          <label htmlFor="login">{t.login.login}</label>
          <input
            className="input"
            id="login"
            name="login"
            autoComplete="username"
            required
            autoFocus={!entry.login}
            defaultValue={entry.login}
          />
        </div>
        <div className="field">
          <label htmlFor="password">{t.login.password}</label>
          <input
            className="input"
            id="password"
            name="password"
            type="password"
            autoComplete="current-password"
            required
            autoFocus={!!entry.login}
          />
        </div>
        <button className="btn btn-primary" type="submit" disabled={pending}>
          {pending ? t.login.pending : t.login.submit}
        </button>
          </>
        )}
        {recovery?.enabled && !passwordHidden && (
          <button
            className="btn btn-ghost small"
            type="button"
            onClick={() => {
              setMode("recover");
              setError(null);
              setNotice(null);
            }}
          >
            {t.login.forgot}
          </button>
        )}
      </form>
      </div>
    </main>
  );
}

/** Pictogramme neutre de l'annuaire d'entreprise : aucune marque n'est reproduite. */
function SsoMark() {
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true">
      <rect x="3" y="4" width="18" height="16" rx="3" />
      <circle cx="9" cy="11" r="2.4" />
      <path d="M5.8 17c.6-1.8 1.8-2.7 3.2-2.7s2.6.9 3.2 2.7M14.5 10h4M14.5 13.5h3" strokeLinecap="round" />
    </svg>
  );
}

/** Fenêtre Ragoria pour Windows : le compte local s'ouvre par la fenêtre elle-même (ADR-0033). */
function DesktopLogin() {
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const d = t.desktop;
  async function open() {
    setPending(true);
    setError(null);
    try {
      await desktop.openSession();
    } catch {
      setError(d.sessionError);
      setPending(false);
    }
  }
  return (
    <div className="login-card">
      <h1>{d.sessionTitle}</h1>
      <p className="small muted">{d.sessionIntro}</p>
      {error && (
        <div className="alert alert-error" role="alert">
          {error}
        </div>
      )}
      <button className="btn btn-primary" type="button" onClick={open} disabled={pending} autoFocus>
        {d.openSession}
      </button>
    </div>
  );
}
