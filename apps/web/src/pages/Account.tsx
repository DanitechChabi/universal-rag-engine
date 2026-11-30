import { useState, type FormEvent } from "react";
import { api, ApiError } from "../api";
import { useAuth } from "../auth";
import { t } from "../i18n";

const m = t.account;

export function Account() {
  const { me } = useAuth();
  const [message, setMessage] = useState<{ tone: "ok" | "error"; text: string } | null>(null);
  const [pending, setPending] = useState(false);

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    const f = new FormData(form);
    const next = String(f.get("new_password") ?? "");
    if (next !== String(f.get("confirm") ?? "")) {
      setMessage({ tone: "error", text: m.mismatch });
      return;
    }
    setPending(true);
    setMessage(null);
    try {
      await api("/auth/password", {
        method: "POST",
        body: JSON.stringify({ current_password: f.get("current_password"), new_password: next }),
      });
      form.reset();
      setMessage({ tone: "ok", text: m.changed });
    } catch (err) {
      const text =
        err instanceof ApiError && err.status === 400
          ? m.wrongCurrent
          : err instanceof ApiError && err.status === 422
            ? err.message
            : err instanceof ApiError && err.status === 429
              ? t.login.tooMany
              : t.login.unavailable;
      setMessage({ tone: "error", text });
    } finally {
      setPending(false);
    }
  }

  return (
    <div className="page">
      <h1>{m.title}</h1>
      <div className="card card-pad">
        <p>
          <strong>{me?.display_name}</strong> <span className="muted">({me?.login})</span>
        </p>
        <p className="small muted">
          {me?.organization} — {me?.roles.map((r) => t.roles[r] ?? r).join(", ")}
        </p>
      </div>
      <form className="card card-pad form-grid" onSubmit={submit}>
        <h2 className="span-all">{m.changeTitle}</h2>
        <p className="small muted span-all">{m.changeIntro}</p>
        {message && (
          <div className={`alert alert-${message.tone} span-all`} role="status">
            {message.text}
          </div>
        )}
        <div className="field span-all">
          <label htmlFor="pw-current">{m.current}</label>
          <input className="input" id="pw-current" name="current_password" type="password" autoComplete="current-password" required />
        </div>
        <div className="field">
          <label htmlFor="pw-new">{m.next}</label>
          <input className="input" id="pw-new" name="new_password" type="password" autoComplete="new-password" required minLength={12} />
        </div>
        <div className="field">
          <label htmlFor="pw-confirm">{m.confirm}</label>
          <input className="input" id="pw-confirm" name="confirm" type="password" autoComplete="new-password" required minLength={12} />
        </div>
        <div>
          <button className="btn btn-primary" type="submit" disabled={pending}>
            {m.submit}
          </button>
        </div>
      </form>
    </div>
  );
}
