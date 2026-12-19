import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { QRCodeSVG } from "qrcode.react";
import {
  CalendarDays,
  Clock3,
  Download,
  MapPin,
  Minus,
  Plus,
  Ticket,
  ChevronRight,
  Copy,
} from "lucide-react";
import { type Listing, money, photo } from "./api";
import {
  useApi,
  useAccount,
  useData,
  Title,
  Notice,
  Wait,
  message,
  schedule,
} from "./shared";

type Info = Pick<Listing, "title" | "category" | "city" | "starts_at"> & {
  ticket_name?: string;
};
type Order = {
  order_id: string;
  event_id: string;
  event_info: Info | null;
  quantity: number;
  total_minor: number;
  expires_at: string;
  status: string;
  reason?: string;
  refund_policy: string;
  refund_minor?: number;
  tickets: { id: string; code: string; used: boolean }[];
};
const pending = ["PaymentPending", "Paid", "Compensating"];
const stateText = (s: string) =>
  (
    ({
      SeatsHeld: "Reserved",
      TicketsIssued: "Confirmed",
      PaymentPending: "Processing",
      Paid: "Preparing tickets",
    }) as Record<string, string>
  )[s] || s;

function Poster({ event }: { event: Info }) {
  return (
    <section className="poster">
      <img src={photo(event)} alt="" />
      <div>
        <small>{event.category}</small>
        <h2>{event.title}</h2>
        <p>
          <CalendarDays />
          {schedule(event)}
        </p>
        <p>
          <MapPin />
          {event.city}, Morocco
        </p>
      </div>
    </section>
  );
}
export function Checkout({ id }: { id: string }) {
  const result = useData<Listing>("events/" + id);
  const [ticket, choose] = useState("");
  const [quantity, qty] = useState(1);
  const [busy, loading] = useState(false);
  const [error, fail] = useState("");
  const { call, refresh } = useApi();
  const go = useNavigate();
  const event = result.data;
  if (!event) return <Wait error={result.error} />;
  const type = event.tickets.find((t) => t.id === ticket) || event.tickets[0];
  if (!type) return <Wait error={new Error()} />;
  async function reserve() {
    if (busy) return;
    loading(true);
    fail("");
    try {
      const receipt = await call<Order>("holds", "POST", {
        event_id: id,
        ticket_type_id: type.id,
        quantity,
      });
      refresh();
      go("/orders/" + receipt.order_id, { replace: true });
    } catch (e) {
      fail(message(e));
      loading(false);
    }
  }
  return (
    <div className="split">
      <Poster event={event} />
      <section className="panel">
        <small>Step 1 of 2</small>
        <h1>Choose tickets</h1>
        {event.tickets.map((t) => (
          <label className="option" key={t.id}>
            <input
              type="radio"
              name="ticket"
              checked={type.id === t.id}
              onChange={() => {
                choose(t.id);
                qty(1);
              }}
            />
            {t.name}
            <b>{money(t.price_minor)}</b>
          </label>
        ))}
        <div className="line">
          Quantity
          <div className="actions">
            <button
              className="quiet"
              aria-label="Fewer tickets"
              disabled={quantity === 1}
              onClick={() => qty(quantity - 1)}
            >
              <Minus />
            </button>
            {quantity}
            <button
              aria-label="More tickets"
              disabled={quantity >= Math.min(100, type.capacity)}
              className="quiet"
              onClick={() => qty(quantity + 1)}
            >
              <Plus />
            </button>
          </div>
        </div>
        <div className="line">
          Total<strong>{money(quantity * type.price_minor)}</strong>
        </div>
        <Notice text={error} />
        <button className="primary full" disabled={busy} onClick={reserve}>
          {busy ? "Reserving…" : "Reserve for 10 minutes"}
          <ChevronRight />
        </button>
        <p>
          Availability is confirmed when you reserve. If the connection drops,
          check <Link to="/dashboard">My tickets</Link> before trying again.
        </p>
      </section>
    </div>
  );
}

export function Wallet() {
  const { email } = useAccount();
  const query = useData<Order[]>("orders");
  const inbox =
    useData<
      {
        order_id: string;
        kind: string;
        channel: string;
        body: string;
        state: string;
      }[]
    >("notifications");
  useEffect(() => {
    const timer = setInterval(() => {
      query.refetch();
      inbox.refetch();
    }, 10000);
    return () => clearInterval(timer);
  }, [query.refetch, inbox.refetch]);
  const [tab, select] = useState("All");
  const [now, tick] = useState(Date.now());
  useEffect(() => {
    const t = setInterval(() => tick(Date.now()), 10000);
    return () => clearInterval(t);
  }, []);
  const orders = query.data || [];
  const list = orders.filter(
    (o) =>
      tab === "All" ||
      (tab === "Tickets"
        ? o.status === "TicketsIssued"
        : o.status === "SeatsHeld" && Date.parse(o.expires_at) > now),
  );
  return (
    <>
      <Title tag={"Attendee · " + email} title="My tickets">
        <Link className="primary" to="/">
          Find events
        </Link>
      </Title>
      {inbox.isError && <Notice text="Notifications unavailable." />}
      {!!inbox.data?.length && (
        <details className="panel">
          <summary>Recent messages ({inbox.data.length})</summary>
          {inbox.data.map((m) => (
            <Link
              className="row"
              key={m.order_id + m.kind + m.channel}
              to={"/orders/" + m.order_id}
            >
              <div>
                <small>
                  {m.channel} / {m.state}
                </small>
                <p>{m.body}</p>
              </div>
            </Link>
          ))}
        </details>
      )}
      <div className="chips">
        {["All", "Tickets", "Reservations"].map((label) => (
          <button
            key={label}
            aria-pressed={tab === label}
            onClick={() => select(label)}
          >
            {label}
          </button>
        ))}
      </div>
      {!query.data ? (
        <Wait error={query.error} />
      ) : !list.length ? (
        <section className="empty panel">
          <h3>No {tab === "All" ? "orders" : tab.toLowerCase()} yet</h3>
          <Link to="/">Explore events</Link>
        </section>
      ) : (
        list.map((o) => (
          <Link key={o.order_id} className="row" to={"/orders/" + o.order_id}>
            {o.event_info && <img src={photo(o.event_info)} alt="" />}
            <div className="grow">
              <h3>
                {o.event_info?.title || "Order " + o.order_id.slice(0, 8)}
              </h3>
              <p>
                {o.event_info && schedule(o.event_info) + " · "}
                {o.quantity} × {o.event_info?.ticket_name || "Ticket"}
              </p>
            </div>
            <span className="badge">
              {o.status === "SeatsHeld" && Date.parse(o.expires_at) <= now
                ? "Expired"
                : stateText(o.status)}
            </span>
            <b>{money(o.total_minor)}</b>
            <ChevronRight />
          </Link>
        ))
      )}
    </>
  );
}

export function OrderPage({ id }: { id: string }) {
  const { headers, call, subject, refresh } = useApi();
  const [mode, select] = useState("success");
  const [busy, loading] = useState(false);
  const [notice, say] = useState("");
  const [now, tick] = useState(Date.now());
  const result = useQuery({
    queryKey: [subject, "order", id],
    queryFn: () => call<Order>("orders/" + id),
    staleTime: 0,
    refetchInterval: (q) =>
      pending.includes(q.state.data?.status || "")
        ? 1200
        : q.state.data?.status === "TicketsIssued"
          ? 10000
          : false,
    retry: false,
  });
  const row = result.data;
  useEffect(() => {
    if (row?.status !== "SeatsHeld") return;
    const timer = setInterval(() => tick(Date.now()), 1000);
    return () => clearInterval(timer);
  }, [row?.status]);
  const lookup = useData<Listing>(
    "events/" + row?.event_id,
    !!row && !row.event_info,
  );
  if (!row) return <Wait error={result.error} />;
  const event = row.event_info || lookup.data;
  const left = Math.max(
    0,
    Math.ceil((Date.parse(row.expires_at) - now) / 1000),
  );
  const held = row.status === "SeatsHeld";
  const refund =
    row.refund_policy === "full"
      ? row.total_minor
      : row.refund_policy === "partial"
        ? Math.ceil(row.total_minor / 2)
        : 0;
  const terms = held
    ? "Release these seats?"
    : "Cancel all tickets? " +
      (refund ? "Refund of " + money(refund) : "No refund") +
      ". This cannot be undone.";
  async function cancel() {
    if (!confirm(terms)) return;
    loading(true);
    say("");
    try {
      await call(
        "orders/" + id + "/cancel?expected=" + row!.refund_policy,
        "POST",
      );
      await refresh();
    } catch (e) {
      say(message(e));
      await result.refetch();
    } finally {
      loading(false);
    }
  }
  async function pay() {
    loading(true);
    say("");
    try {
      await call("orders/" + id + "/pay", "POST", { mode });
      await refresh();
    } catch (e) {
      say(message(e));
      await result.refetch();
    } finally {
      loading(false);
    }
  }
  async function download(ticket: string) {
    try {
      const response = await fetch(
        "/api/orders/" + id + "/tickets/" + ticket + ".pdf",
        { headers },
      );
      if (!response.ok) throw new Error();
      const url = URL.createObjectURL(await response.blob());
      const a = document.createElement("a");
      a.href = url;
      a.download = "EventHub-" + ticket + ".pdf";
      a.click();
      setTimeout(() => URL.revokeObjectURL(url), 30000);
    } catch {
      say("PDF unavailable. Please try again.");
    }
  }
  return (
    <div className="split">
      {event ? <Poster event={event} /> : <h2>Order {id.slice(0, 8)}</h2>}
      <section className="panel">
        <small>{held ? "Step 2 of 2" : "Order · " + id.slice(0, 8)}</small>
        <h1>
          {held
            ? left
              ? "Checkout"
              : "Reservation expired"
            : row.status === "TicketsIssued"
              ? "Your tickets"
              : stateText(row.status)}
        </h1>
        <div className="line">
          {row.quantity} × {row.event_info?.ticket_name || "Admission"}
          <strong>{money(row.total_minor)}</strong>
        </div>
        {held && left > 0 ? (
          <>
            <p className="timer">
              <Clock3 />
              Time left {Math.floor(left / 60)}:
              {String(left % 60).padStart(2, "0")}
            </p>
            <label>
              Simulated payment
              <select value={mode} onChange={(e) => select(e.target.value)}>
                <option value="success">Successful payment</option>
                <option value="decline">Card declined</option>
                <option value="timeout">Timeout and refund</option>
                <option value="5xx">Provider error</option>
              </select>
            </label>
            <p>Demo checkout. No real money will be charged.</p>
            <button className="primary full" onClick={pay} disabled={busy}>
              {busy
                ? "Processing…"
                : row.total_minor
                  ? "Pay " + money(row.total_minor)
                  : "Confirm free tickets"}
            </button>
          </>
        ) : pending.includes(row.status) ? (
          <p role="status">
            Your order is being processed. You can return to My tickets at any
            time.
          </p>
        ) : row.status !== "TicketsIssued" ? (
          <>
            <p>
              {row.reason || "The hold has ended. Reserve again to continue."}
            </p>
            {row.refund_minor !== undefined && (
              <p>
                {row.refund_minor
                  ? "Refunded " + money(row.refund_minor)
                  : "No refund"}
              </p>
            )}
            {row.reason !== "Event cancelled" && (
              <Link className="primary" to={"/checkout/" + row.event_id}>
                Reserve again
              </Link>
            )}
          </>
        ) : null}
        {row.tickets.map((t, i) => (
          <div className="pass" key={t.id}>
            <div className="line">
              <Ticket /> Ticket {i + 1}
              <span className="badge">
                {t.used ? "Checked in" : "Admit one"}
              </span>
            </div>
            <QRCodeSVG
              value={t.code}
              size={210}
              marginSize={4}
              title={"Ticket " + (i + 1)}
            />
            <div className="actions">
              <button className="primary" onClick={() => download(t.id)}>
                <Download />
                PDF
              </button>
              <button
                className="quiet"
                onClick={async () => {
                  try {
                    await navigator.clipboard.writeText(t.code);
                    say("Ticket code copied.");
                  } catch {
                    say("Clipboard unavailable.");
                  }
                }}
              >
                <Copy />
                Copy code
              </button>
            </div>
          </div>
        ))}
        {((held && left > 0) ||
          (row.status === "TicketsIssued" &&
            !row.tickets.some((t) => t.used) &&
            event &&
            Date.parse(event.starts_at) > Date.now())) && (
          <button className="quiet" disabled={busy} onClick={cancel}>
            {held ? "Release reservation" : "Cancel order"}
          </button>
        )}
        <Notice text={notice} />
      </section>
    </div>
  );
}
