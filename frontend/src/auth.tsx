import { useEffect, useState, type FormEvent } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import {
  ArrowLeft,
  ArrowRight,
  Eye,
  EyeOff,
  LockKeyhole,
  Mail,
} from "lucide-react";
import { api, ApiError, type User } from "./api";

type Session = { token: string; expires: number; email: string };
const key = "eventhub.session";
function initial(): Session | null {
  try {
    const s = JSON.parse(sessionStorage.getItem(key) || "null");
    return s?.expires > Date.now() ? s : null;
  } catch {
    return null;
  }
}
const me = (token: string) =>
  api<User>("me", { headers: { Authorization: "Bearer " + token } });

export function useSession() {
  const cache = useQueryClient();
  const [session, set] = useState(initial);
  const [user, identify] = useState<User | null>(null);
  function logout() {
    cache.clear();
    sessionStorage.removeItem(key);
    set(null);
    identify(null);
  }
  useEffect(() => {
    if (!session) return;
    let active = true;
    function check() {
      if (!session) return;
      if (session.expires <= Date.now()) return logout();
      me(session.token)
        .then((u) => {
          if (active) identify(u);
        })
        .catch(() => {
          if (active) logout();
        });
    }
    if (!user) check();
    const timer = setTimeout(logout, Math.max(session.expires - Date.now(), 0));
    window.addEventListener("focus", check);
    return () => {
      active = false;
      clearTimeout(timer);
      window.removeEventListener("focus", check);
    };
  }, [session]);

  async function login(email: string, password: string) {
    const data = await api<{ access_token: string; expires_in: number }>(
      "auth/login",
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email, password }),
      },
    );
    const profile = await me(data.access_token);
    const s = {
      token: data.access_token,
      expires: Date.now() + data.expires_in * 1000,
      email,
    };
    sessionStorage.setItem(key, JSON.stringify(s));
    identify(profile);
    set(s);
  }
  return { user, email: session?.email, token: session?.token, login, logout };
}

export function Auth({
  register,
  login,
}: {
  register: boolean;
  login: ReturnType<typeof useSession>["login"];
}) {
  const [visible, show] = useState(false);
  const [error, fail] = useState("");
  const [busy, pending] = useState(false);
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const next = params.get("next") || "";
  const redirect =
    /^\/(checkout|orders)\/[a-f0-9-]{36}$/.test(next) || next === "/dashboard"
      ? next
      : "";
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (busy) return;
    const form = new FormData(e.currentTarget);
    const email = String(form.get("email")).trim();
    const password = String(form.get("password"));
    if (register && password !== form.get("confirm"))
      return fail("Passwords do not match.");
    fail("");
    pending(true);
    let created = false;
    try {
      if (register) {
        await api("auth/register", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ email, password }),
        });
        created = true;
      }
      await login(email, password);
      navigate(redirect || "/", { replace: true });
    } catch (err) {
      fail(
        created
          ? "Account created. Sign in to continue."
          : err instanceof ApiError
            ? err.status === 409
              ? "This email may already be registered. Try signing in."
              : err.message
            : "Could not reach EventHub. Please try again.",
      );
    } finally {
      pending(false);
    }
  }
  return (
    <main className="auth wrap">
      <div className="auth-photo">
        <span>Casablanca · Morocco</span>
        <h2>Jazz by the Sea</h2>
      </div>
      <form onSubmit={submit}>
        <Link to="/" className="back">
          <ArrowLeft size={16} /> Discover events
        </Link>
        <h1>{register ? "Create an account" : "Welcome back"}</h1>
        <p>
          {register
            ? "Join EventHub as an attendee."
            : "Log in to your EventHub account."}
        </p>
        <label>
          Email address
          <span className="field">
            <Mail />
            <input
              type="email"
              name="email"
              autoComplete="email"
              required
              maxLength={254}
              placeholder="you@example.com"
            />
          </span>
        </label>
        <label>
          Password
          <span className="field">
            <LockKeyhole />
            <input
              type={visible ? "text" : "password"}
              name="password"
              autoComplete={register ? "new-password" : "current-password"}
              required
              minLength={10}
              maxLength={128}
              placeholder={
                register ? "At least 10 characters" : "Your password"
              }
            />
            <button
              type="button"
              aria-label={visible ? "Hide password" : "Show password"}
              onClick={() => show(!visible)}
            >
              {visible ? <EyeOff /> : <Eye />}
            </button>
          </span>
        </label>
        {register && (
          <label>
            Confirm password
            <span className="field">
              <LockKeyhole />
              <input
                type={visible ? "text" : "password"}
                name="confirm"
                autoComplete="new-password"
                required
                placeholder="Repeat your password"
              />
            </span>
          </label>
        )}
        {error && <div role="alert">{error}</div>}
        <button disabled={busy} className="primary">
          {busy ? "Please wait…" : register ? "Create account" : "Log in"}
          <ArrowRight size={18} />
        </button>
        <p>
          {register ? "Already have an account?" : "New to EventHub?"}{" "}
          <Link
            to={
              (register ? "/login" : "/register") +
              (redirect ? "?next=" + encodeURIComponent(redirect) : "")
            }
          >
            {register ? "Log in" : "Sign up"}
          </Link>
        </p>
      </form>
    </main>
  );
}
