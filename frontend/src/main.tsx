import { useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  BrowserRouter,
  Link,
  Navigate,
  NavLink,
  Route,
  Routes,
  useLocation,
  useSearchParams,
} from "react-router-dom";
import {
  QueryClient,
  QueryClientProvider,
  useQuery,
} from "@tanstack/react-query";
import {
  ArrowRight,
  ArrowLeft,
  CalendarDays,
  ChevronDown,
  CircleUserRound,
  Clock3,
  Cpu,
  Drama,
  Heart,
  LayoutGrid,
  LogOut,
  MapPin,
  MicVocal,
  Music2,
  Search,
  Sparkles,
  Trophy,
  Utensils,
  X,
  Ticket,
  LayoutDashboard,
} from "lucide-react";
import "@fontsource-variable/manrope";
import "@fontsource-variable/space-grotesk";
import "./style.css";
import {
  catalog,
  photo,
  when,
  dayKey,
  money,
  price,
  type Listing,
} from "./api";
import { Auth, useSession } from "./auth";
import { Account, PrivatePage } from "./workspace";
import "./workspace.css";

const cache = new QueryClient({
  defaultOptions: { queries: { staleTime: 30000, retry: 1 } },
});
const categories = {
  Music: Music2,
  Sports: Trophy,
  Food: Utensils,
  Arts: Drama,
  Comedy: MicVocal,
  Technology: Cpu,
};
const featured = [
  "Atlas Sound Festival",
  "Atlantic Surf Open",
  "Neon Nights",
  "Jazz by the Sea",
];
const dateText = (e: Listing) =>
  when(e, {
    weekday: "short",
    month: "short",
    day: "numeric",
    year: "numeric",
  });
const timeText = (e: Listing) =>
  when(e, { hour: "numeric", minute: "2-digit" });
type SelectEvent = (event: Listing) => void;

function Hero({ events, open }: { events: Listing[]; open: SelectEvent }) {
  const [index, change] = useState(0);
  const slides = [...events]
    .sort(
      (a, b) =>
        (featured.indexOf(a.title) + 1 || 99) -
        (featured.indexOf(b.title) + 1 || 99),
    )
    .slice(0, 4);
  const i = index % slides.length;
  const event = slides[i];
  const shift = (n: number) => change((i + n + slides.length) % slides.length);
  return (
    <section className="hero" aria-label="Featured events">
      <img key={event.id} src={photo(event)} alt="" fetchPriority="high" />
      <div className="hero-body" aria-live="polite">
        <div className="featured">
          <Sparkles size={15} fill="currentColor" /> Featured event
        </div>
        <h1>{event.title}</h1>
        <div className="meta">
          <span>
            <CalendarDays />
            {dateText(event)}
          </span>
          <span>
            <MapPin />
            {event.city}, Morocco
          </span>
        </div>
        <button className="primary" onClick={() => open(event)}>
          View event <ArrowRight size={18} />
        </button>
      </div>
      {slides.length > 1 && (
        <div className="carousel">
          <div>
            {slides.map((s, j) => (
              <button
                key={s.id}
                onClick={() => change(j)}
                aria-label={"Feature " + s.title}
                aria-current={i === j}
              />
            ))}
          </div>
          <button aria-label="Previous event" onClick={() => shift(-1)}>
            <ArrowLeft />
          </button>
          <button aria-label="Next event" onClick={() => shift(1)}>
            <ArrowRight />
          </button>
        </div>
      )}
    </section>
  );
}

function Detail({
  event,
  close,
  saved,
  toggle,
}: {
  event: Listing;
  close: () => void;
  saved: boolean;
  toggle: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    dialog.current?.showModal();
    document.body.style.overflow = "hidden";
    return () => {
      document.body.style.overflow = "";
    };
  }, []);
  return (
    <dialog
      ref={dialog}
      onClose={close}
      onClick={(e) => {
        if (e.target === dialog.current) dialog.current.close();
      }}
      aria-labelledby="detail-title"
    >
      <article>
        <img src={photo(event)} alt="" />
        <button
          className="round"
          aria-label="Close"
          onClick={() => dialog.current?.close()}
        >
          <X />
        </button>
        <div className="detail">
          <small>{event.category}</small>
          <h2 id="detail-title">{event.title}</h2>
          <div className="meta">
            <span>
              <CalendarDays />
              {dateText(event)}
            </span>
            <span>
              <Clock3 />
              {timeText(event)}
            </span>
            <span>
              <MapPin />
              {event.city}
            </span>
          </div>
          <p>{event.description}</p>
          {event.tickets.map((t) => (
            <div className="ticket" key={t.id}>
              {t.name}
              <strong>{money(t.price_minor)}</strong>
            </div>
          ))}
          <div className="purchase">
            <Link className="primary" to={"/checkout/" + event.id}>
              <Ticket size={18} />
              Get tickets
            </Link>
            <button className="primary secondary" onClick={toggle}>
              <Heart size={17} fill={saved ? "currentColor" : "none"} />
              {saved ? "Remove from saved" : "Save event"}
            </button>
          </div>
        </div>
      </article>
    </dialog>
  );
}

function Browse({
  onlySaved,
  account,
}: {
  onlySaved: boolean;
  account: string;
}) {
  const [params, set] = useSearchParams();
  const q = params.get("q")?.trim().toLowerCase() || "";
  const city = params.get("city") || "";
  const day = params.get("date") || "";
  const category = params.get("category") || "";
  const [detail, open] = useState<Listing | null>(null);
  const [count, expand] = useState(8);
  const key = "eventhub.saved." + account;
  const [saved, save] = useState<string[]>(() => {
    try {
      return JSON.parse(localStorage.getItem(key) || "[]");
    } catch {
      return [];
    }
  });
  function toggle(id: string) {
    const next = saved.includes(id)
      ? saved.filter((s) => s !== id)
      : [...saved, id];
    save(next);
    localStorage.setItem(key, JSON.stringify(next));
  }
  function filter(name: string, val: string) {
    const next = new URLSearchParams(params);
    if (val) next.set(name, val);
    else next.delete(name);
    set(next, { replace: true });
    expand(8);
  }
  const result = useQuery({
    queryKey: ["events"],
    queryFn: ({ signal }) => catalog(signal),
  });
  if (result.isPending)
    return (
      <main className="wrap loading" role="status">
        Loading events…
      </main>
    );
  if (result.isError)
    return (
      <main className="wrap empty">
        <h2>Events are unavailable</h2>
        <button className="primary" onClick={() => result.refetch()}>
          Try again
        </button>
      </main>
    );
  const upcoming = result.data.filter(
    (e) => Date.parse(e.starts_at) > Date.now(),
  );
  const pool = onlySaved
    ? upcoming.filter((e) => saved.includes(e.id))
    : upcoming;
  const cities = [...new Set(pool.map((e) => e.city))].sort();
  const types = [...new Set(pool.map((e) => e.category))];
  const visible = pool.filter(
    (e) =>
      (!city || e.city === city) &&
      (!day || dayKey(new Date(e.starts_at)) === day) &&
      (!category || e.category === category) &&
      q
        .split(/\s+/)
        .every((word) =>
          [e.title, e.city, e.category, e.description]
            .join(" ")
            .toLowerCase()
            .includes(word),
        ),
  );
  const active = !!(q || city || day || category);
  const hero = !onlySaved && !q && upcoming.length > 0;
  return (
    <main className="wrap">
      {hero && <Hero events={upcoming} open={open} />}
      <section className="discovery">
        <div className="toolbar">
          <h2>
            {onlySaved
              ? "Saved events"
              : q
                ? "Search results"
                : "Explore events"}
          </h2>
          <div className="filters">
            <label>
              <MapPin />
              {city || "All cities"}
              <ChevronDown />
              <select
                aria-label="City"
                value={city}
                onChange={(e) => filter("city", e.target.value)}
              >
                <option value="">All cities</option>
                {cities.map((c) => (
                  <option key={c}>{c}</option>
                ))}
              </select>
            </label>
            <label>
              <CalendarDays />
              {day || "Any date"}
              <ChevronDown />
              <input
                type="date"
                aria-label="Event date"
                value={day}
                min={dayKey(new Date())}
                onChange={(e) => filter("date", e.target.value)}
                onClick={(e) => e.currentTarget.showPicker?.()}
              />
            </label>
            {active && (
              <button className="reset" onClick={() => set({})}>
                Clear
              </button>
            )}
          </div>
        </div>
        <div className="chips">
          <button
            aria-pressed={!category}
            onClick={() => filter("category", "")}
          >
            <LayoutGrid />
            All
          </button>
          {types.map((type) => {
            const Icon =
              categories[type as keyof typeof categories] || Sparkles;
            return (
              <button
                key={type}
                aria-pressed={type === category}
                onClick={() =>
                  filter("category", category === type ? "" : type)
                }
              >
                <Icon />
                {type}
              </button>
            );
          })}
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-x-5 gap-y-9">
          {visible.slice(0, count).map((e, i) => {
            const liked = saved.includes(e.id);
            return (
              <article key={e.id} className="card">
                <button className="event" onClick={() => open(e)}>
                  <div className="cover">
                    <img
                      src={photo(e)}
                      alt=""
                      loading={i < 4 ? "eager" : "lazy"}
                    />
                    <span className="date">
                      {when(e, { month: "short" })}
                      <b>{when(e, { day: "2-digit" })}</b>
                    </span>
                  </div>
                  <div className="caption">
                    <small>{e.category}</small>
                    <h3>{e.title}</h3>
                    <div className="meta">
                      <span>
                        <MapPin />
                        {e.city}
                      </span>
                      <span>
                        <Clock3 />
                        {timeText(e)}
                      </span>
                    </div>
                    <strong>
                      {e.tickets.length > 1 ? "From " : ""}
                      {money(price(e))}
                    </strong>
                  </div>
                </button>
                <button
                  className="round"
                  aria-label={(liked ? "Unsave " : "Save ") + e.title}
                  aria-pressed={liked}
                  onClick={() => toggle(e.id)}
                >
                  <Heart fill={liked ? "currentColor" : "none"} />
                </button>
              </article>
            );
          })}
        </div>
        {!visible.length && (
          <div className="empty">
            <h3>
              {active
                ? "No matching events"
                : onlySaved
                  ? "No saved events yet"
                  : "No upcoming events"}
            </h3>
            {active ? (
              <button onClick={() => set({})}>Clear filters</button>
            ) : onlySaved ? (
              <Link to="/">Explore events</Link>
            ) : (
              <p>Check back soon for new dates.</p>
            )}
          </div>
        )}
        {visible.length > count && (
          <button className="more" onClick={() => expand(count + 8)}>
            Show more events <ChevronDown size={17} />
          </button>
        )}
      </section>
      {detail && (
        <Detail
          event={detail}
          close={() => open(null)}
          saved={saved.includes(detail.id)}
          toggle={() => toggle(detail.id)}
        />
      )}
    </main>
  );
}

function App() {
  const { pathname } = useLocation();
  const [params, set] = useSearchParams();
  const auth = useSession();
  const saved = pathname === "/saved";
  const browsing = pathname === "/" || saved;
  const term = params.get("q") || "";
  const profile = useRef<HTMLDetailsElement>(null);
  function search(value: string) {
    const next = new URLSearchParams(params);
    if (value) next.set("q", value);
    else next.delete("q");
    set(next, { replace: true });
  }
  useEffect(() => {
    window.scrollTo(0, 0);
    if (profile.current) profile.current.open = false;
  }, [pathname]);
  return (
    <>
      <header>
        <div className="bar wrap">
          <Link to="/" className="brand">
            <img width="34" height="34" src="/mark.svg" alt="" />
            EventHub
          </Link>
          {browsing && (
            <>
              <nav>
                <NavLink end to="/">
                  Discover
                </NavLink>
                <NavLink to="/saved" aria-label="Saved events">
                  <Heart size={18} />
                  <span>Saved</span>
                </NavLink>
              </nav>
              <div className="search">
                <Search size={18} />
                <input
                  aria-label="Search events"
                  placeholder="Search events, cities..."
                  maxLength={150}
                  value={term}
                  onChange={(e) => search(e.target.value)}
                />
                {term && (
                  <button aria-label="Clear search" onClick={() => search("")}>
                    <X size={16} />
                  </button>
                )}
              </div>
            </>
          )}
          {auth.user && (
            <Link className="worklink" to="/dashboard" aria-label="Dashboard">
              <LayoutDashboard size={18} />
              <span>
                {auth.user.role === "attendee" ? "My tickets" : "Dashboard"}
              </span>
            </Link>
          )}
          <div className="account">
            {auth.user ? (
              <details
                ref={profile}
                onBlur={(e) => {
                  if (!e.currentTarget.contains(e.relatedTarget))
                    e.currentTarget.open = false;
                }}
              >
                <summary>
                  <CircleUserRound size={22} />
                  <span>{auth.user.role.replaceAll("_", " ")}</span>
                  <ChevronDown size={16} />
                </summary>
                <div>
                  <b>{auth.email}</b>
                  <p>{auth.user.role.replaceAll("_", " ")}</p>
                  <Link
                    to="/dashboard"
                    onClick={() => {
                      if (profile.current) profile.current.open = false;
                    }}
                  >
                    Dashboard
                  </Link>
                  <button onClick={auth.logout}>
                    <LogOut size={17} />
                    Log out
                  </button>
                </div>
              </details>
            ) : (
              <>
                <Link to="/login">Log in</Link>
                <Link className="primary" to="/register">
                  Sign up
                </Link>
              </>
            )}
          </div>
        </div>
      </header>
      <Account.Provider value={auth}>
        <Routes>
          {["/dashboard", "/checkout/:id", "/orders/:id"].map((path) => (
            <Route
              key={path}
              path={path}
              element={<PrivatePage key={pathname + auth.user?.subject} />}
            />
          ))}
          {["/", "/saved"].map((path) => (
            <Route
              key={path}
              path={path}
              element={
                <Browse
                  key={pathname + auth.user?.subject}
                  account={auth.user?.subject || "guest"}
                  onlySaved={saved}
                />
              }
            />
          ))}
          {["/login", "/register"].map((path) => (
            <Route
              key={path}
              path={path}
              element={
                auth.user ? (
                  <Navigate
                    to={auth.user.role === "attendee" ? "/" : "/dashboard"}
                    replace
                  />
                ) : (
                  <Auth
                    key={path}
                    register={path === "/register"}
                    login={auth.login}
                  />
                )
              }
            />
          ))}
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </Account.Provider>
      <footer className="wrap">
        © {new Date().getFullYear()} EventHub <span>Morocco · MAD</span>
      </footer>
    </>
  );
}

createRoot(document.getElementById("root")!).render(
  <QueryClientProvider client={cache}>
    <BrowserRouter>
      <App />
    </BrowserRouter>
  </QueryClientProvider>,
);
