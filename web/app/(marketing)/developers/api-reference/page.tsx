import { CodeBlock } from "@/components/docs/code-block";
import { CodeTabs } from "@/components/docs/code-tabs";
import { DocsShell } from "@/components/docs/docs-shell";
import { Callout, EndpointList, RefTable } from "@/components/docs/primitives";
import { developers, reference } from "@/content/developers";
import { pageMetadata } from "@/lib/seo";

export const metadata = pageMetadata({
  title: "API reference",
  description:
    "Every Fleet OS Partner API endpoint: quotes, booking, listing, cancellation and webhook configuration, with request and response bodies.",
  path: "/developers/api-reference",
});

const QUOTE_REQUEST = `POST ${developers.apiBase}/partner/quotes

{
  "pickup_lat": 5.5560,
  "pickup_lng": -0.1820,
  "dropoff_lat": 5.6360,
  "dropoff_lng": -0.1530
}`;

const QUOTE_RESPONSE = `{
  "base_fare": 10.0,
  "distance_km": 7.4,
  "distance_fee": 14.36,
  "service_fee": 2.0,
  "total_fare": 26.36
}`;

const BOOK_REQUEST = `curl -X POST ${developers.apiBase}/partner/deliveries \\
  -H "Authorization: Bearer $SOMA_API_KEY" \\
  -H "Content-Type: application/json" \\
  -d '{
    "pickup_address": "Osu, Accra",
    "pickup_lat": 5.5560, "pickup_lng": -0.1820,
    "dropoff_address": "East Legon, Accra",
    "dropoff_lat": 5.6360, "dropoff_lng": -0.1530,
    "package_size": "small",
    "package_description": "Two shirts, boxed",
    "recipient_name": "Ama",
    "recipient_phone": "+233209876543",
    "payment_method": "paystack",
    "verification_method": "otp"
  }'`;

const BOOK_JS = `const res = await fetch("${developers.apiBase}/partner/deliveries", {
  method: "POST",
  headers: {
    Authorization: \`Bearer \${process.env.SOMA_API_KEY}\`,
    "Content-Type": "application/json",
  },
  body: JSON.stringify({
    pickup_address: "Osu, Accra",
    pickup_lat: 5.556, pickup_lng: -0.182,
    dropoff_address: "East Legon, Accra",
    dropoff_lat: 5.636, dropoff_lng: -0.153,
    package_size: "small",
    package_description: "Two shirts, boxed",
    recipient_name: "Ama",
    recipient_phone: "+233209876543",
    payment_method: "paystack",
    verification_method: "otp",
  }),
});
const delivery = await res.json();`;

const BOOK_PY = `import os
import requests

res = requests.post(
    "${developers.apiBase}/partner/deliveries",
    headers={"Authorization": f"Bearer {os.environ['SOMA_API_KEY']}"},
    json={
        "pickup_address": "Osu, Accra",
        "pickup_lat": 5.5560, "pickup_lng": -0.1820,
        "dropoff_address": "East Legon, Accra",
        "dropoff_lat": 5.6360, "dropoff_lng": -0.1530,
        "package_size": "small",
        "package_description": "Two shirts, boxed",
        "recipient_name": "Ama",
        "recipient_phone": "+233209876543",
        "payment_method": "paystack",
        "verification_method": "otp",
    },
)
delivery = res.json()`;

const BOOK_RESPONSE = `{
  "id": "8f3b2c1e-...",
  "status": "pending",
  "pickup_address": "Osu, Accra",
  "dropoff_address": "East Legon, Accra",
  "package_size": "small",
  "recipient_name": "Ama",
  "recipient_phone": "+233209876543",
  "rider_id": null,
  "base_fare": 10.0,
  "distance_km": 7.4,
  "distance_fee": 14.36,
  "service_fee": 2.0,
  "total_fare": 26.36,
  "payment_method": "paystack",
  "payment_status": "pending",
  "verification_method": "otp",
  "created_at": "2026-07-30T10:14:03Z",
  "events": [
    { "status": "pending", "created_at": "2026-07-30T10:14:03Z" }
  ]
}`;

const GEOCODE = `# 1. Search. No key needed on either of these.
curl "${developers.apiBase}/places/autocomplete?q=A%26C%20Mall"

# [{ "place_id": "ChIJ…", "title": "A&C Mall", "subtitle": "East Legon, Accra" }]

# 2. Turn the one you want into coordinates.
curl "${developers.apiBase}/places/resolve?place_id=ChIJ…"

# { "address": "A&C Mall, East Legon, Accra", "lat": 5.6360, "lng": -0.1530 }`;

const GEOCODE_JS = `const base = "${developers.apiBase}";

// 1. Search as the customer types. No key on either call.
const suggestions = await fetch(
  \`\${base}/places/autocomplete?q=\${encodeURIComponent(query)}\`,
).then((r) => r.json());
// [{ place_id: "ChIJ…", title: "A&C Mall", subtitle: "East Legon, Accra" }]

// 2. Resolve the one they picked into the point you book with.
const { address, lat, lng } = await fetch(
  \`\${base}/places/resolve?place_id=\${encodeURIComponent(placeId)}\`,
).then((r) => r.json());`;

const GEOCODE_PY = `import requests

BASE = "${developers.apiBase}"

# 1. Search. No key on either call.
suggestions = requests.get(
    f"{BASE}/places/autocomplete", params={"q": query}, timeout=10
).json()
# [{"place_id": "ChIJ…", "title": "A&C Mall", "subtitle": "East Legon, Accra"}]

# 2. Resolve the one they picked into the point you book with.
place = requests.get(
    f"{BASE}/places/resolve", params={"place_id": place_id}, timeout=10
).json()
place["lat"], place["lng"]`;

const MULTI_DROP = `{
  "pickup_address": "Osu, Accra",
  "pickup_lat": 5.5560, "pickup_lng": -0.1820,

  "additional_stops": [
    {
      "dropoff_address": "Airport Residential, Accra",
      "dropoff_lat": 5.6050, "dropoff_lng": -0.1760,
      "recipient_name": "Kofi",
      "recipient_phone": "+233201234567",
      "package_size": "small"
    }
  ],

  "dropoff_address": "East Legon, Accra",
  "dropoff_lat": 5.6360, "dropoff_lng": -0.1530,
  "package_size": "small",
  "recipient_name": "Ama",
  "recipient_phone": "+233209876543",
  "payment_method": "paystack"
}`;

const LIST = `curl "${developers.apiBase}/partner/deliveries?limit=20&offset=0" \\
  -H "Authorization: Bearer $SOMA_API_KEY"`;

const LIST_JS = `const url = new URL("${developers.apiBase}/partner/deliveries");
url.search = new URLSearchParams({ limit: "20", offset: "0" }).toString();

const res = await fetch(url, {
  headers: { Authorization: \`Bearer \${process.env.SOMA_API_KEY}\` },
});
const deliveries = await res.json();`;

const LIST_PY = `import os
import requests

res = requests.get(
    "${developers.apiBase}/partner/deliveries",
    headers={"Authorization": f"Bearer {os.environ['SOMA_API_KEY']}"},
    params={"limit": 20, "offset": 0},
)
deliveries = res.json()`;

export default function ApiReferencePage() {
  return (
    <DocsShell
      current="/developers/api-reference"
      title={reference.title}
      intro={reference.intro}
    >
      <EndpointList endpoints={reference.endpoints} />

      <h2>Quote a route</h2>
      <p>
        Optional — booking prices the delivery itself. Use it to show a customer
        a fare before they commit.
      </p>
      <CodeBlock code={QUOTE_REQUEST} lang="json" title="Request" />
      <CodeBlock code={QUOTE_RESPONSE} lang="json" title="200 response" />

      <h2>Book a delivery</h2>
      <p>
        The one call that matters. Fleet OS prices the route against the
        fleet&rsquo;s own rate card and starts looking for one of their riders
        immediately. Nothing is charged here: how the recipient pays is between
        them and the fleet, and cash on delivery is the default.
      </p>
      <CodeTabs
        samples={[
          { label: "curl", lang: "bash", code: BOOK_REQUEST },
          { label: "JavaScript", lang: "javascript", code: BOOK_JS },
          { label: "Python", lang: "python", code: BOOK_PY },
        ]}
      />
      <CodeBlock code={BOOK_RESPONSE} lang="json" title="201 response" />

      <h3>Request fields</h3>
      <RefTable
        caption="Fields accepted when booking a delivery"
        columns={[
          { key: "name", header: "Field", mono: true },
          { key: "type", header: "Type" },
          { key: "note", header: "Notes" },
        ]}
        rows={reference.bookingFields.map((field) => ({
          name: field.name,
          type: `${field.type}${field.required ? "" : " · optional"}`,
          note: field.note,
        }))}
      />

      <Callout title="Coordinates do the work">
        The addresses are labels for the rider to read; the coordinates are what
        Fleet OS prices and navigates on. If your own data only has a text
        address, resolve it before booking rather than sending an approximate
        pin — a wrong pickup pin is the single most common cause of a slow
        collection. The two endpoints below do the resolving.
      </Callout>

      <h3>{reference.geocoding.heading}</h3>
      <p>{reference.geocoding.body}</p>
      <EndpointList endpoints={reference.geocoding.endpoints} />
      <CodeTabs
        samples={[
          { label: "curl", lang: "bash", code: GEOCODE },
          { label: "JavaScript", lang: "javascript", code: GEOCODE_JS },
          { label: "Python", lang: "python", code: GEOCODE_PY },
        ]}
      />
      <p>{reference.geocoding.note}</p>

      <h3>Multiple drop-offs</h3>
      <p>
        One rider can carry up to ten earlier stops before the destination in
        the fields above. Send them in <code>additional_stops</code>, in the
        order you want them visited — each is a drop in its own right, with its
        own recipient, phone and parcel. The fare is priced over the whole
        route, and the delivery only reaches <code>delivered</code> once the
        last stop is handed over.
      </p>
      <CodeBlock code={MULTI_DROP} lang="json" title="Booking body" />
      <RefTable
        caption="Fields of one entry in additional_stops"
        columns={[
          { key: "name", header: "Field", mono: true },
          { key: "type", header: "Type" },
          { key: "note", header: "Notes" },
        ]}
        rows={reference.stopFields.map((field) => ({
          name: field.name,
          type: `${field.type}${field.required ? "" : " · optional"}`,
          note: field.note,
        }))}
      />

      <h2>Track a delivery</h2>
      <p>
        Fetch one by id for its current status and full event trail, or list the
        account&rsquo;s deliveries newest-first. Both are the same records the
        dashboard shows.
      </p>
      <CodeTabs
        samples={[
          { label: "curl", lang: "bash", code: LIST },
          { label: "JavaScript", lang: "javascript", code: LIST_JS },
          { label: "Python", lang: "python", code: LIST_PY },
        ]}
      />

      <h3>Statuses</h3>
      <p>
        A delivery moves forward only. Three of these are terminal — nothing
        follows them.
      </p>
      <RefTable
        caption="Delivery statuses and what each one means"
        columns={[
          { key: "status", header: "Status", mono: true },
          { key: "meaning", header: "Meaning" },
        ]}
        rows={reference.statuses.map((row) => ({
          status: row.status,
          meaning: row.meaning,
        }))}
      />

      <h2>Cancel a delivery</h2>
      <p>
        <code>POST /partner/deliveries/&#123;id&#125;/cancel</code> works until
        the rider has the parcel in hand. Before a rider accepts it costs
        nothing. Afterwards you are cancelling a rider already on their way, so
        do it quickly or not at all. Past <code>picked_up</code> the call returns
        a <code>400</code>: the parcel is on a bike across town, and the way to
        deal with that is to call the rider from the delivery record.
      </p>

      <h2>Pagination</h2>
      <p>
        List endpoints take <code>limit</code> (default 20, max 100) and{" "}
        <code>offset</code>. They return a plain JSON array — there is no
        envelope and no cursor. Page until you get back fewer rows than you
        asked for.
      </p>
    </DocsShell>
  );
}
