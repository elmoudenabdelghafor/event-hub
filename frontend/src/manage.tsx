import { useEffect, useState, type FormEvent } from "react";
import { useQuery } from "@tanstack/react-query";
import { Plus, ScanLine, ArrowLeft, Check } from "lucide-react";
import { type Listing, photo, money } from "./api";
import {
  useAccount,
  useApi,
  useData,
  Title,
  Stats,
  Notice,
  Wait,
  message,
  schedule,
} from "./shared";
import { Scanner } from "./scanner";

type Config = {
  branding: string;
  fee_bps: number;
  refund_policy: string;
  channels: string[];
};
type Company = { name: string; tenant_id: string };
type Person = { email: string; role: string; id: string; blocked: boolean };
type Sale = {
  sold: number;
  scanned: number;
  revenue: number;
  remaining: number;
  event_id: string;
};
function tabs(items: string[], tab: string, change: (value: string) => void) {
  return (
    <div className="chips">
      {items.map((item) => (
        <button
          key={item}
          aria-pressed={tab === item}
          onClick={() => change(item)}
        >
          {item}
        </button>
      ))}
    </div>
  );
}
function values(e: FormEvent<HTMLFormElement>) {
  e.preventDefault();
  return Object.fromEntries(new FormData(e.currentTarget)) as Record<
    string,
    string
  >;
}
function localTime(iso: string) {
  const d = new Date(iso);
  return new Date(d.getTime() - d.getTimezoneOffset() * 60000)
    .toISOString()
    .slice(0, 16);
}
function Credentials() {
  return (
    <>
      <label>
        Email
        <input required type="email" name="email" autoComplete="off" />
      </label>
      <label>
        Initial password
        <input
          required
          type="password"
          name="password"
          minLength={10}
          maxLength={128}
          autoComplete="new-password"
          placeholder="At least 10 characters"
        />
      </label>
    </>
  );
}
function useAction() {
  const [notice, say] = useState("");
  const [busy, pending] = useState(false);
  const { refresh } = useApi();
  async function run(fn: () => Promise<unknown>, text: string) {
    if (busy) return;
    pending(true);
    say("");
    try {
      await fn();
      say(text);
      await refresh();
    } catch (e) {
      say(message(e));
    } finally {
      pending(false);
    }
  }
  return { run, busy, notice, say };
}

function Editor({ event, back }: { event?: Listing; back: () => void }) {
  const [draft, set] = useState(event);
  const { run, busy, notice } = useAction();
  const { call } = useApi();
  function save(e: FormEvent<HTMLFormElement>) {
    const f = values(e);
    run(
      async () => {
        const body = { ...f, starts_at: new Date(f.starts_at).toISOString() };
        const updated = await call<Listing>(
          draft ? "tenant/events/" + draft.id : "tenant/events",
          draft ? "PUT" : "POST",
          body,
        );
        set(updated);
      },
      draft
        ? "Changes saved."
        : "Draft created. Add at least one ticket type for review.",
    );
  }
  function ticket(e: FormEvent<HTMLFormElement>) {
    const form = e.currentTarget,
      f = values(e);
    run(async () => {
      set(
        await call<Listing>("tenant/events/" + draft?.id + "/tickets", "POST", {
          name: f.name,
          capacity: Number(f.capacity),
          price_minor: Math.round(Number(f.price) * 100),
        }),
      );
      form.reset();
    }, "Ticket type added.");
  }
  return (
    <>
      <button className="quiet" onClick={back}>
        <ArrowLeft />
        All events
      </button>
      <Notice text={notice} />
      <div className="split editor">
        <form className="panel" onSubmit={save}>
          <small>Event details</small>
          <h2>{draft ? "Edit draft" : "Create event"}</h2>
          <label>
            Event title
            <input
              required
              maxLength={100}
              name="title"
              defaultValue={draft?.title}
            />
          </label>
          <div className="pair">
            <label>
              City
              <input
                required
                maxLength={100}
                name="city"
                defaultValue={draft?.city}
              />
            </label>
            <label>
              Category
              <input
                required
                name="category"
                maxLength={100}
                list="categories"
                defaultValue={draft?.category}
              />
            </label>
          </div>
          <datalist id="categories">
            {["Music", "Sports", "Comedy", "Food", "Arts", "Technology"].map(
              (c) => (
                <option key={c}>{c}</option>
              ),
            )}
          </datalist>
          <label>
            Start time ({Intl.DateTimeFormat().resolvedOptions().timeZone})
            <input
              type="datetime-local"
              required
              name="starts_at"
              min={localTime(new Date().toISOString())}
              defaultValue={draft && localTime(draft.starts_at)}
            />
          </label>
          <label>
            Description
            <textarea
              name="description"
              rows={4}
              maxLength={4000}
              defaultValue={draft?.description}
            />
          </label>
          <button className="primary" disabled={busy}>
            {draft ? "Save changes" : "Create draft"}
          </button>
        </form>
        <form className="panel" onSubmit={ticket}>
          <small>Admission</small>
          <h2>Ticket types</h2>
          {!draft ? (
            <p>Create your draft to add tickets.</p>
          ) : (
            <>
              {draft.tickets.map((t) => (
                <div className="line" key={t.id}>
                  {t.name} × {t.capacity}
                  <b>{money(t.price_minor)}</b>
                </div>
              ))}
              <label>
                Ticket name
                <input
                  name="name"
                  required
                  maxLength={100}
                  placeholder="General admission"
                />
              </label>
              <div className="pair">
                <label>
                  Price (MAD)
                  <input
                    type="number"
                    name="price"
                    required
                    step=".01"
                    min="0"
                    max="1000000"
                  />
                </label>
                <label>
                  Capacity
                  <input
                    type="number"
                    required
                    name="capacity"
                    min={1}
                    max={1000000}
                  />
                </label>
              </div>
              <button disabled={busy} className="quiet">
                <Plus />
                Add ticket type
              </button>
              <p>
                All drafts are visible to platform reviewers. Approval publishes
                the event and locks ticket definitions.
              </p>
              <button type="button" className="primary" onClick={back}>
                <Check />
                Done
              </button>
            </>
          )}
        </form>
      </div>
    </>
  );
}

function Team() {
  const team = useData<Person[]>("tenant/staff");
  const { call } = useApi();
  const { run, busy, notice } = useAction();
  return (
    <div className="split">
      <section className="panel">
        <h2>Staff members</h2>
        {!team.data ? (
          <Wait error={team.error} />
        ) : team.data.length === 0 ? (
          <p>No staff accounts yet.</p>
        ) : (
          team.data.map((s) => (
            <div className="line" key={s.id}>
              {s.email}
              <button
                className="quiet"
                disabled={busy}
                onClick={() => {
                  if (confirm("Remove access for " + s.email + "?"))
                    run(
                      () => call("tenant/staff/" + s.id, "DELETE"),
                      "Access removed.",
                    );
                }}
              >
                Remove
              </button>
            </div>
          ))
        )}
      </section>
      <form
        className="panel"
        onSubmit={(e) => {
          const f = values(e),
            form = e.currentTarget;
          run(async () => {
            await call("tenant/staff", "POST", f);
            form.reset();
          }, "Staff account created.");
        }}
      >
        <h2>Add staff</h2>
        <Credentials />
        <button className="primary" disabled={busy}>
          Create staff account
        </button>
        <Notice text={notice} />
      </form>
    </div>
  );
}
function Settings({ config }: { config: Config }) {
  const { call } = useApi();
  const { run, busy, notice } = useAction();
  return (
    <form
      className="panel narrow"
      onSubmit={(e) => {
        const f = values(e);
        run(
          () =>
            call("tenant/config", "PUT", {
              branding: f.branding,
              fee_bps: Math.round(+f.fees * 100),
              refund_policy: f.refunds,
              channels: f.channels.split(","),
            }),
          "Settings saved.",
        );
      }}
    >
      <h2>Organization settings</h2>
      <label>
        Brand name
        <input
          name="branding"
          maxLength={80}
          required
          defaultValue={config.branding}
        />
      </label>
      <label>
        Fee (%)
        <input
          name="fees"
          type="number"
          min={0}
          max={100}
          step=".01"
          required
          defaultValue={config.fee_bps / 100}
        />
      </label>
      <label>
        Refund policy
        <select name="refunds" defaultValue={config.refund_policy}>
          <option value="full">Full</option>
          <option value="partial">Partial (50%)</option>
          <option value="none">None</option>
        </select>
      </label>
      <label>
        Notification channels
        <select
          name="channels"
          defaultValue={[...config.channels].sort().join(",")}
        >
          <option value="email">Email</option>
          <option value="sms">SMS</option>
          <option value="email,sms">Email and SMS</option>
        </select>
      </label>
      <p>
        These settings apply to upcoming messages and attendee cancellations.
        Event cancellation refunds all active paid orders in full.
      </p>
      <button disabled={busy} className="primary">
        Save settings
      </button>
      <Notice text={notice} />
    </form>
  );
}

function EventRow({
  event,
  sale,
  children,
}: {
  event: Listing;
  sale?: Sale;
  children: React.ReactNode;
}) {
  const capacity = event.tickets.reduce((n, t) => n + t.capacity, 0);
  return (
    <div className="row">
      <img src={photo(event)} alt="" />
      <div className="grow">
        <span className="badge">{event.state}</span>
        <h3>{event.title}</h3>
        <p>
          {schedule(event)} · {event.city}
        </p>
        <p>
          {capacity} capacity ·{" "}
          {event.tickets
            .map((t) => t.name + " " + money(t.price_minor))
            .join(" / ") || "No tickets"}
        </p>
        {sale && (
          <p>
            {sale.remaining} remaining / {sale.sold} sold · {sale.scanned}{" "}
            checked in · {money(sale.revenue)}
          </p>
        )}
        <details>
          <summary>Details</summary>
          <p>{event.description || "No description"}</p>
        </details>
      </div>
      <div className="actions">{children}</div>
    </div>
  );
}
export function Organizer() {
  const { user } = useAccount();
  const admin = user?.role === "tenant_admin";
  const { events, call, subject } = useApi();
  const company = useData<Company & { config: Config }>("tenant");
  const sales = useData<Sale[]>("tenant/sales");
  useEffect(() => {
    const timer = setInterval(() => sales.refetch(), 5000);
    return () => clearInterval(timer);
  }, [sales.refetch]);
  const list = useQuery({
    queryKey: [subject, "manage"],
    queryFn: () => events("tenant/events"),
  });
  const [tab, change] = useState("Events");
  const [draft, edit] = useState<Listing>();
  const { run, busy, notice } = useAction();
  const total = (field: "sold" | "scanned" | "revenue" | "remaining") =>
    sales.data?.reduce((n, s) => n + s[field], 0);
  const switchTab = (t: string) => {
    edit(undefined);
    change(t);
  };
  if (tab === "Editor")
    return <Editor event={draft} back={() => switchTab("Events")} />;
  return (
    <>
      <Title
        tag="Organizer workspace"
        title={company.data?.name || "Organizer"}
      >
        <button className="quiet" onClick={() => change("Check-in")}>
          <ScanLine />
          Check-in
        </button>
        <button className="primary" onClick={() => switchTab("Editor")}>
          <Plus />
          Create event
        </button>
      </Title>
      <Stats
        items={[
          ["Seats remaining", total("remaining") ?? "—"],
          ["Tickets sold", total("sold") ?? "—"],
          ["Checked in", total("scanned") ?? "—"],
          [
            "Net revenue",
            sales.data
              ? (total("revenue")! / 100).toLocaleString() + " MAD"
              : "—",
          ],
        ]}
      />
      {sales.isError && <Notice text="Sales totals unavailable." />}
      {tabs(
        ["Events", "Check-in", ...(admin ? ["Team", "Settings"] : [])],
        tab,
        switchTab,
      )}
      {tab === "Team" ? (
        <Team />
      ) : tab === "Settings" ? (
        company.data ? (
          <Settings config={company.data.config} />
        ) : (
          <Wait error={company.error} />
        )
      ) : tab === "Check-in" ? (
        <Scanner />
      ) : (
        <>
          <Notice text={notice} />
          {!list.data ? (
            <Wait error={list.error} />
          ) : list.data.length === 0 ? (
            <h3>Create your first event to get started.</h3>
          ) : (
            list.data.map((e) => (
              <EventRow
                key={e.id}
                event={e}
                sale={sales.data?.find((s) => s.event_id === e.id)}
              >
                {e.state === "draft" && (
                  <button
                    className="quiet"
                    onClick={() => {
                      edit(e);
                      change("Editor");
                    }}
                  >
                    Edit
                  </button>
                )}
                {e.state !== "cancelled" && (
                  <button
                    className="quiet danger"
                    disabled={busy}
                    onClick={() => {
                      const del = e.state === "draft";
                      if (
                        confirm(
                          (del ? "Delete draft " : "Cancel event ") +
                            e.title +
                            "? This cannot be undone." +
                            (del
                              ? ""
                              : " Active orders will be cancelled and fully refunded."),
                        )
                      )
                        run(
                          () =>
                            call(
                              "tenant/events/" + e.id + (del ? "" : "/cancel"),
                              del ? "DELETE" : "POST",
                            ),
                          del ? "Draft deleted." : "Event cancelled.",
                        );
                    }}
                  >
                    {e.state === "draft" ? "Delete" : "Cancel event"}
                  </button>
                )}
              </EventRow>
            ))
          )}
        </>
      )}
    </>
  );
}

export function Administration() {
  const { call, events, subject } = useApi();
  const companies = useData<Company[]>("tenants");
  const users = useData<Person[]>("moderation/users");
  const [tab, change] = useState("Events");
  const [filter, choose] = useState("");
  const [term, search] = useState("");
  const { run, busy, notice, say } = useAction();
  const orgs = companies.data || [];
  const list = useQuery({
    queryKey: [subject, "reviews", orgs.map((o) => o.tenant_id)],
    enabled: !!companies.data,
    queryFn: async () => {
      const rows: Listing[] = [];
      for (const org of orgs)
        rows.push(
          ...(await events("moderation/tenants/" + org.tenant_id + "/events")),
        );
      return rows;
    },
  });
  const rows = list.data || [];
  const filtered = rows.filter(
    (e) =>
      (!filter || filter === e.tenant_id) &&
      e.title.toLowerCase().includes(term.toLowerCase()),
  );
  const switchTab = (s: string) => {
    if (s === "Users") void users.refetch();
    if (s === "Events") void list.refetch();
    if (s === "Organizations") void companies.refetch();
    search("");
    choose("");
    change(s);
    say("");
  };
  return (
    <>
      <Title tag="Platform administration" title="Overview">
        <button
          className="primary"
          onClick={() => switchTab("New organization")}
        >
          <Plus />
          New organization
        </button>
      </Title>
      <Stats
        items={[
          ["Organizations", companies.data?.length ?? "—"],
          ["Users", users.data?.length ?? "—"],
          [
            "Published",
            list.data
              ? rows.filter((e) => e.state === "published").length
              : "—",
          ],
          [
            "Drafts",
            list.data ? rows.filter((e) => e.state === "draft").length : "—",
          ],
        ]}
      />
      {tabs(["Events", "Organizations", "Users"], tab, switchTab)}
      <Notice text={notice} />
      {tab === "New organization" ? (
        <form
          className="panel narrow"
          onSubmit={(e) => {
            const f = values(e);
            run(async () => {
              await call("tenants", "POST", {
                name: f.name,
                admin: { email: f.email, password: f.password },
                config: { branding: f.branding },
              });
              switchTab("Organizations");
            }, "Organization created.");
          }}
        >
          <h2>New organization</h2>
          <label>
            Company name
            <input name="name" maxLength={100} required />
          </label>
          <label>
            Brand name
            <input name="branding" maxLength={80} required />
          </label>
          <h3>Administrator account</h3>
          <Credentials />
          <button disabled={busy} className="primary">
            Create organization
          </button>
        </form>
      ) : tab === "Users" ? (
        <>
          <input
            className="filter"
            aria-label="Find user"
            placeholder="Search email or role"
            value={term}
            onChange={(e) => search(e.target.value)}
          />
          {!users.data ? (
            <Wait error={users.error} />
          ) : (
            users.data
              .filter((u) =>
                (u.email + " " + u.role)
                  .toLowerCase()
                  .includes(term.toLowerCase()),
              )
              .map((u) => (
                <div className="row" key={u.id}>
                  <div className="grow">
                    <h3>{u.email}</h3>
                    <p>
                      {u.role?.replaceAll("_", " ")} ·{" "}
                      {u.blocked ? "Blocked" : "Active"}
                    </p>
                  </div>
                  {u.id !== subject && (
                    <button
                      className="quiet"
                      disabled={busy}
                      onClick={() => {
                        if (
                          confirm(
                            (u.blocked ? "Unblock " : "Block ") + u.email + "?",
                          )
                        )
                          run(
                            () =>
                              call(
                                "moderation/users/" +
                                  u.id +
                                  "/block?blocked=" +
                                  !u.blocked,
                                "PUT",
                              ),
                            "User status updated.",
                          );
                      }}
                    >
                      {u.blocked ? "Unblock" : "Block"}
                    </button>
                  )}
                </div>
              ))
          )}
        </>
      ) : !companies.data ? (
        <Wait error={companies.error} />
      ) : tab === "Organizations" ? (
        orgs.map((o) => (
          <div className="row" key={o.tenant_id}>
            <div className="grow">
              <h3>{o.name}</h3>
              <p>
                {rows.filter((e) => e.tenant_id === o.tenant_id).length} events
              </p>
            </div>
            <button
              className="quiet"
              onClick={() => {
                switchTab("Events");
                choose(o.tenant_id);
              }}
            >
              Review events
            </button>
          </div>
        ))
      ) : (
        <>
          <div className="pair">
            <input
              className="filter"
              aria-label="Find event"
              placeholder="Search event title"
              value={term}
              onChange={(e) => search(e.target.value)}
            />
            <select
              aria-label="Organization"
              className="filter"
              value={filter}
              onChange={(e) => choose(e.target.value)}
            >
              <option value="">All organizations</option>
              {orgs.map((o) => (
                <option key={o.tenant_id} value={o.tenant_id}>
                  {o.name}
                </option>
              ))}
            </select>
          </div>
          {!list.data ? (
            <Wait error={list.error} />
          ) : !filtered.length ? (
            <h3>No events found</h3>
          ) : (
            filtered.map((e) => (
              <EventRow key={e.id} event={e}>
                <span>
                  {orgs.find((o) => o.tenant_id === e.tenant_id)?.name}
                </span>
                {e.state !== "cancelled" &&
                  [
                    e.state === "published" ? "suspend" : "approve",
                    "remove",
                  ].map((action) => (
                    <button
                      className="quiet"
                      key={action}
                      disabled={
                        busy || (action === "approve" && !e.tickets.length)
                      }
                      onClick={() => {
                        if (confirm(action + " " + e.title + "?"))
                          run(
                            () =>
                              call(
                                "moderation/tenants/" +
                                  e.tenant_id +
                                  "/events/" +
                                  e.id +
                                  "/" +
                                  action,
                                "POST",
                              ),
                            "Event status updated.",
                          );
                      }}
                    >
                      {action[0].toUpperCase() + action.slice(1)}
                    </button>
                  ))}
              </EventRow>
            ))
          )}
        </>
      )}
    </>
  );
}
