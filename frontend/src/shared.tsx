import { createContext, useContext, type ReactNode } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { ArrowLeft, RefreshCw } from "lucide-react";
import { api, ApiError, type Listing, when } from "./api";
import type { useSession } from "./auth";

export const Account = createContext<ReturnType<typeof useSession>>(null!);
export const useAccount = () => useContext(Account);
export function useApi() {
  const { token, user } = useAccount();
  const cache = useQueryClient();
  const headers = { Authorization: "Bearer " + token };
  async function call<T>(path: string, method = "GET", body?: unknown) {
    return api<T>(path, {
      method,
      headers: { ...headers, "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  }
  async function events(path: string) {
    const rows: Listing[] = [];
    for (let offset = 0; ; offset += 100) {
      const page = await call<{ events: Listing[] }>(
        path + "?limit=100&offset=" + offset,
      );
      rows.push(...page.events);
      if (page.events.length < 100) return rows;
    }
  }
  return {
    headers,
    call,
    events,
    subject: user!.subject,
    refresh: () => cache.invalidateQueries(),
  };
}
export function useData<T>(path: string, enabled = true) {
  const { call, subject } = useApi();
  return useQuery({
    queryKey: [subject, path],
    queryFn: () => call<T>(path),
    enabled,
    staleTime: 0,
    retry: false,
  });
}
export const message = (e: unknown) =>
  e instanceof ApiError
    ? e.message
    : "The request could not be completed. Please try again.";
export function Wait({ error }: { error?: unknown }) {
  return (
    <section role="status" className="empty">
      {error ? (
        <>
          <h3>{message(error)}</h3>
          <button onClick={() => location.reload()}>Reload</button>
        </>
      ) : (
        "Loading…"
      )}
    </section>
  );
}
export function Back({ home = false }: { home?: boolean }) {
  return (
    <Link className="back" to={home ? "/" : "/dashboard"}>
      <ArrowLeft size={16} />
      {home ? "Discover events" : "Dashboard"}
    </Link>
  );
}
export const schedule = (e: Pick<Listing, "starts_at">) =>
  when(e, {
    day: "numeric",
    month: "short",
    year: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
export function Stats({ items }: { items: [string, ReactNode][] }) {
  return (
    <div className="metrics">
      {items.map(([label, value]) => (
        <div key={label}>
          <span>{label}</span>
          <strong>{value}</strong>
        </div>
      ))}
    </div>
  );
}
export function Title({
  title,
  tag,
  children,
}: {
  title: string;
  tag: string;
  children?: ReactNode;
}) {
  const { refresh } = useApi();
  return (
    <div className="heading">
      <div>
        <small>{tag}</small>
        <h1>{title}</h1>
      </div>
      <div className="actions">
        {children}
        <button
          className="quiet"
          onClick={() => refresh()}
          aria-label="Refresh dashboard"
        >
          <RefreshCw size={16} />
        </button>
      </div>
    </div>
  );
}
export function Notice({ text }: { text: string }) {
  return text ? (
    <p className="notice" role="status">
      {text}
    </p>
  ) : null;
}
