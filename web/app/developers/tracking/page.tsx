import type { Metadata } from "next";
import { CodeBlock } from "@/components/docs/code-block";
import { CodeTabs } from "@/components/docs/code-tabs";
import { DocsShell } from "@/components/docs/docs-shell";
import { Callout, RefTable } from "@/components/docs/primitives";
import { developers, tracking } from "@/content/developers";
import { site } from "@/content/site";

export const metadata: Metadata = {
  title: "Tracking a delivery",
  description:
    "Show your customer where their parcel is: status-only from the webhook you already receive, or the rider's live position from one open endpoint you can plot on your own map.",
  alternates: { canonical: "/developers/tracking" },
};

const STATUS_CURL = `# The webhook already told you this:
# { "event": "delivery.in_transit", "status": "in_transit", … }

# Ask on demand when you cannot be called back:
curl ${developers.apiBase}/partner/deliveries/8f3b2c1e-… \\
  -H "Authorization: Bearer $SOMA_API_KEY"`;

const STATUS_JS = `// Your key is a server credential — this never runs in a browser.
const res = await fetch(
  \`${developers.apiBase}/partner/deliveries/\${deliveryId}\`,
  { headers: { Authorization: \`Bearer \${process.env.SOMA_API_KEY}\` } },
);
const delivery = await res.json();

delivery.status; // "in_transit"
delivery.events; // every change so far, each with created_at`;

const STATUS_PY = `import os

import requests

res = requests.get(
    f"${developers.apiBase}/partner/deliveries/{delivery_id}",
    headers={"Authorization": f"Bearer {os.environ['SOMA_API_KEY']}"},
    timeout=10,
)
res.raise_for_status()
delivery = res.json()

delivery["status"]  # "in_transit"
delivery["events"]  # every change so far, each with created_at`;

const PUBLIC_CURL = `# No key. The delivery id is the credential, so this is safe
# to call from your customer's browser.
curl ${developers.apiBase}/track/8f3b2c1e-…/public`;

const PUBLIC_JS = `// No Authorization header, and no proxy of your own needed:
// the endpoint answers cross-origin requests from any site.
const res = await fetch(
  \`${developers.apiBase}/track/\${deliveryId}/public\`,
);
// 404 is the only error worth special-casing: no delivery with that id.
if (!res.ok) throw new Error(\`tracking failed: \${res.status}\`);
const tracking = await res.json();

tracking.status;    // "in_transit"
tracking.eta_min;   // 12, or null when the trip is not live
tracking.rider;     // null until a rider accepts`;

const PUBLIC_PY = `import requests

res = requests.get(
    f"${developers.apiBase}/track/{delivery_id}/public", timeout=10
)
# 404 is the only error worth special-casing: no delivery with that id.
res.raise_for_status()
tracking = res.json()

tracking["status"]   # "in_transit"
tracking["eta_min"]  # 12, or None when the trip is not live
tracking["rider"]    # None until a rider accepts`;

const PUBLIC_RESPONSE = `{
  "reference": "SOMA-8F3B2C1E",
  "status": "in_transit",
  "package_size": "small",

  "pickup_address": "Osu, Accra",
  "pickup_lat": 5.5560, "pickup_lng": -0.1820,
  "dropoff_address": "East Legon, Accra",
  "dropoff_lat": 5.6360, "dropoff_lng": -0.1530,
  "recipient_name": "Ama M.",

  "eta_min": 12,

  "rider": {
    "name": "Kwame A.",
    "vehicle": "Honda CG125",
    "rating": 4.8,
    "lat": 5.5900,
    "lng": -0.1700
  },

  "stops": [],
  "events": [
    { "status": "pending",   "lat": null,   "lng": null,    "created_at": "…" },
    { "status": "accepted",  "lat": 5.5561, "lng": -0.1822, "created_at": "…" },
    { "status": "picked_up", "lat": 5.5560, "lng": -0.1820, "created_at": "…" }
  ]
}`;

const POLL_JS = `const TERMINAL = ["delivered", "cancelled", "expired"];

// Poll while it moves, stop when it lands. An interval left running on a
// finished delivery is the usual way integrations burn their rate limit.
export function track(deliveryId, onUpdate) {
  let timer;

  const tick = async () => {
    const res = await fetch(
      \`${developers.apiBase}/track/\${deliveryId}/public\`,
    );
    if (!res.ok) return; // 404 = wrong id; anything else, try again next tick
    const data = await res.json();

    onUpdate(data);
    if (!TERMINAL.includes(data.status)) timer = setTimeout(tick, 6000);
  };

  tick();
  return () => clearTimeout(timer);
}`;

const POLL_PY = `import time

import requests

TERMINAL = {"delivered", "cancelled", "expired"}

def track(delivery_id: str):
    """Yield each snapshot until the delivery reaches a terminal state."""
    while True:
        res = requests.get(
            f"${developers.apiBase}/track/{delivery_id}/public", timeout=10
        )
        res.raise_for_status()
        data = res.json()

        yield data
        if data["status"] in TERMINAL:
            return
        time.sleep(6)`;

const MAP_JS = `// Any map library works — this is Google Maps, but the payload is
// only coordinates, so Leaflet, Mapbox or MapLibre are the same few lines.
const map = new google.maps.Map(el, { center: pickup, zoom: 13 });
const rider = new google.maps.Marker({ map, icon: RIDER_PIN });

track(deliveryId, (data) => {
  // The route is always there.
  drawRoute(map, [
    { lat: data.pickup_lat, lng: data.pickup_lng },
    ...data.stops.map((s) => ({ lat: s.dropoff_lat, lng: s.dropoff_lng })),
    { lat: data.dropoff_lat, lng: data.dropoff_lng },
  ]);

  // The rider is not. Null before one accepts, after the drop, and any
  // time their app stops reporting — so hide the dot, never throw.
  const live = data.rider && data.rider.lat != null;
  rider.setVisible(Boolean(live));
  if (live) rider.setPosition({ lat: data.rider.lat, lng: data.rider.lng });

  setEta(data.eta_min); // null when the trip is not live
});`;

const HOSTED = `${site.url}/track?id=8f3b2c1e-…`;

export default function TrackingPage() {
  return (
    <DocsShell
      current="/developers/tracking"
      title={tracking.title}
      intro={tracking.intro}
    >
      <h2>Two levels</h2>
      {tracking.modes.map((mode) => (
        <div key={mode.name}>
          <h3>{mode.name}</h3>
          <p>
            <strong>{mode.tagline}</strong> {mode.body}
          </p>
          <p>
            <em>Best for:</em> {mode.best}
          </p>
        </div>
      ))}

      <h2>Status only</h2>
      <p>
        Nothing new to call. The webhook you already receive carries the status,
        and the delivery endpoint answers on demand if you cannot be called
        back. Map the five forward states onto a progress line and you are done
        — that is what most customers actually read.
      </p>
      <CodeTabs
        samples={[
          { label: "curl", lang: "bash", code: STATUS_CURL },
          { label: "JavaScript", lang: "javascript", code: STATUS_JS },
          { label: "Python", lang: "python", code: STATUS_PY },
        ]}
      />

      <h2>The rider&rsquo;s live position</h2>
      <p>
        One open endpoint carries everything a map needs: both ends of the
        route, each drop on a multi-drop trip, the arrival estimate, and the
        rider&rsquo;s current coordinates while they are riding.
      </p>
      <CodeTabs
        samples={[
          { label: "curl", lang: "bash", code: PUBLIC_CURL },
          { label: "JavaScript", lang: "javascript", code: PUBLIC_JS },
          { label: "Python", lang: "python", code: PUBLIC_PY },
        ]}
      />
      <CodeBlock code={PUBLIC_RESPONSE} lang="json" title="200 response" />

      <h3>What comes back</h3>
      <RefTable
        caption="Fields on the public tracking response"
        columns={[
          { key: "name", header: "Field", mono: true },
          { key: "type", header: "Type" },
          { key: "note", header: "Notes" },
        ]}
        rows={tracking.payloadFields.map((field) => ({
          name: field.name,
          type: field.type,
          note: field.note,
        }))}
      />

      <Callout title="Redacted on purpose">
        This response is readable by anyone holding the delivery id, so it
        carries no phone number, no fare and no handover code, and names are cut
        to a first name and an initial. That is deliberate: it is what makes the
        id safe to put in a customer&rsquo;s browser. Your server can still read
        the full record with your key at{" "}
        <code>GET /partner/deliveries/{"{id}"}</code>.
      </Callout>

      <h3>Polling it</h3>
      <CodeTabs
        samples={[
          { label: "JavaScript", lang: "javascript", code: POLL_JS },
          { label: "Python", lang: "python", code: POLL_PY },
        ]}
      />

      <h3>Putting it on a map</h3>
      <p>
        The payload is coordinates and nothing else, so it fits whatever map you
        already run. Two rules carry most of the correctness: draw the route
        from the fields that are always present, and treat the rider&rsquo;s dot
        as something that may be missing at any moment.
      </p>
      <CodeBlock code={MAP_JS} lang="javascript" title="Plotting the rider" />

      <h2>Getting it right</h2>
      {tracking.rules.map((rule) => (
        <div key={rule.heading}>
          <h3>{rule.heading}</h3>
          <p>{rule.body}</p>
        </div>
      ))}

      <h2>{tracking.hosted.heading}</h2>
      <p>{tracking.hosted.body}</p>
      <CodeBlock code={HOSTED} lang="text" title="The hosted page" />
    </DocsShell>
  );
}
