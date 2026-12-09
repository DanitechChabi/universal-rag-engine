import { GitHubMark, GoogleMark } from "../components/BrandIcons";
import { LoginStory } from "../components/LoginStory";
import { LoginVideo } from "../components/LoginVideo";
import { useQuery } from "@tanstack/react-query";
import { useEffect, useState, type FormEvent } from "react";
import { Navigate, useLocation } from "react-router";
import { isAndroidApp } from "../android";
import { api, ApiError } from "../api";
import { useAuth } from "../auth";
import { desktop, isDesktop } from "../desktop";
import { t } from "../i18n";
import { overrideStatusBar } from "../theme";

export function Login() {
  const { me, login } = useAuth();
  const location = useLocation();
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const [mode, setMode] = useState<"login" | "recover">("login");
  const [notice, setNotice] = useState<string | null>(null);
  const page = useQuery({
    queryKey: ["login-page"],
    queryFn: () =>
      api<{
        organization: string | null;
        recovery: { enabled: boolean; help: string | null };
        oauth?: string[];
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
      else setError(t.login.invalid);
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
        <form
          className="login-card"
          onSubmit={submitRecovery}
          aria-labelledby="recover-title"
        >
          <h1 id="recover-title">{t.login.recoveryTitle}</h1>
          <p className="small muted">
            {recovery?.help || t.login.recoveryHelp}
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
              autoFocus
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
        {providers.length > 0 && (
          <div className="oauth">
            {providers.map((p) => (
              <a key={p} className="btn oauth-btn" href={`/api/v1/auth/oauth/${p}/start`}>
                {p === "google" ? <GoogleMark /> : <GitHubMark />}
                {t.login.continueWith(p === "google" ? "Google" : "GitHub")}
              </a>
            ))}
            <div className="oauth-sep">
              <span>{t.login.or}</span>
            </div>
          </div>
        )}
        <div className="field">
          <label htmlFor="login">{t.login.login}</label>
          <input
            className="input"
            id="login"
            name="login"
            autoComplete="username"
            required
            autoFocus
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
          />
        </div>
        <button className="btn btn-primary" type="submit" disabled={pending}>
          {pending ? t.login.pending : t.login.submit}
        </button>
        {recovery?.enabled && (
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
