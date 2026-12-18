export type Listing = {
  id: string;
  tenant_id: string;
  state: "draft" | "published" | "suspended" | "cancelled";
  title: string;
  description: string;
  starts_at: string;
  city: string;
  category: string;
  tickets: {
    id: string;
    price_minor: number;
    name: string;
    capacity: number;
  }[];
};

export type User = { subject: string; role: string; tenant_id: string | null };
export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const res = await fetch("/api/" + path, {
    signal: AbortSignal.timeout(12000),
    ...init,
  });
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new ApiError(
      res.status,
      typeof body.detail === "string"
        ? body.detail
        : "Check your details and try again.",
    );
  }
  return res.json();
}

export async function catalog(signal: AbortSignal) {
  const rows: Listing[] = [];
  for (let offset = 0; ; offset += 100) {
    const page = await api<{ events: Listing[] }>(
      "events?limit=100&offset=" + offset,
      { signal },
    );
    rows.push(...page.events);
    if (page.events.length < 100) return rows;
  }
}

const covers: Record<string, string> = {
  "Atlas Sound Festival": "stage",
  "Jazz by the Sea": "jazz",
  "Atlantic Surf Open": "surf",
  "Neon Nights": "music",
  "Taste of Morocco": "food",
  "Rabat City Run": "run",
  "The Comedy Club": "comedy",
  "Future Makers Summit": "tech",
  "Rhythms of Brass": "sax",
  "Midnight Sessions": "party",
  "Stories on Canvas": "art",
  "Golden Hour Live": "fest",
  "Sunday Social": "atlas",
};
const categoryImages: Record<string, string> = {
  music: "stage",
  sports: "run",
  food: "food",
  arts: "art",
  comedy: "comedy",
  technology: "tech",
};
export function photo(e: Pick<Listing, "title" | "category">) {
  return (
    "/images/" +
    (covers[e.title] || categoryImages[e.category.toLowerCase()] || "party") +
    ".jpg"
  );
}
export const money = (minor: number) =>
  minor ? (minor / 100).toLocaleString("en-US") + " MAD" : "Free";
export const price = (e: Listing) =>
  Math.min(...e.tickets.map((t) => t.price_minor));
export function when(
  e: Pick<Listing, "starts_at">,
  options: Intl.DateTimeFormatOptions,
) {
  return new Date(e.starts_at).toLocaleString("en-US", {
    ...options,
    timeZone: "Africa/Casablanca",
  });
}
export const dayKey = (d: Date) =>
  d.toLocaleDateString("sv-SE", { timeZone: "Africa/Casablanca" });
