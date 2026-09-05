"use client";

/**
 * Who can get into this console, and from where.
 *
 * The second half is the one that has been waiting. Slice 5 made sessions
 * opaque and revocable — a row in `fleet_sessions`, killable with one UPDATE —
 * specifically so that removing a dispatcher, or responding to a stolen
 * laptop, takes effect on the *next request* rather than whenever a 30-day JWT
 * happened to expire. Slice 8 built `GET /fleet/sessions` and
 * `DELETE /fleet/sessions/{id}` to expose it. Neither has ever had a screen.
 *
 * Until it has a button it is a property of the schema, not a feature. This is
 * the button.
 */

import { usePathname, useRouter } from "next/navigation";
import { useCallback, useState } from "react";
import { Button, Field, Notice, Select } from "@/components/ui";
import {
  ConfirmAction,
  EmptyState,
  Panel,
  relativeTime,
} from "@/components/console/ui";
import {
  ApiError,
  fleetApi,
  type FleetSession,
  type Member,
} from "@/lib/fleet-api";
import { onSessionLost } from "@/lib/console-session";
import { useLiveQuery, POLL_ELSEWHERE } from "@/lib/live/use-live-query";

const ROLES = [
  { value: "viewer", label: "Viewer — can look, cannot change anything" },
  { value: "dispatcher", label: "Dispatcher — works the board and the jobs" },
  { value: "owner", label: "Owner — also settings, billing and people" },
] as const;

export function TeamView() {
  const router = useRouter();
  const pathname = usePathname();
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [armed, setArmed] = useState<string | null>(null);
  const [email, setEmail] = useState("");
  const [role, setRole] = useState<string>("dispatcher");

  const members = useLiveQuery<Member[]>({
    fetcher: useCallback(() => fleetApi.members(), []),
    intervals: { foreground: POLL_ELSEWHERE },
    errorMessage: "Couldn't load your team just now.",
    onAuthError: onSessionLost(router.replace, pathname),
  });
  const sessions = useLiveQuery<FleetSession[]>({
    fetcher: useCallback(() => fleetApi.sessions(), []),
    intervals: { foreground: POLL_ELSEWHERE },
  });

  async function act(key: string, run: () => Promise<unknown>, after?: () => void) {
    setBusy(key);
    setError(null);
    try {
      await run();
      setArmed(null);
      (after ?? members.refresh)();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "That didn't work.");
    } finally {
      setBusy(null);
    }
  }

  return (
    <div className="space-y-6">
      {error && <Notice tone="error">{error}</Notice>}

      <Panel
        title="Invite someone"
        description="They get an email with a link to set a password. Nobody signs themselves up to your console."
      >
        <form
          className="flex flex-wrap items-end gap-3"
          onSubmit={(event) => {
            event.preventDefault();
            act("invite", () => fleetApi.invite(email.trim(), role), () => {
              setEmail("");
              members.refresh();
            });
          }}
        >
          <div className="min-w-[16rem] flex-1">
            <Field
              label="Email"
              type="email"
              value={email}
              onChange={setEmail}
              required
            />
          </div>
          <div className="min-w-[16rem] flex-1">
            <Select
              label="Role"
              value={role}
              onChange={setRole}
              options={[...ROLES]}
            />
          </div>
          <Button type="submit" busy={busy === "invite"} disabled={!email.trim()}>
            Send the invite
          </Button>
        </form>
      </Panel>

      <Panel title="Your team">
        {(members.data ?? []).length === 0 && !members.loading ? (
          <EmptyState
            icon="users"
            title="Just you"
            body="Invite a dispatcher above and they can work the board without seeing your billing."
          />
        ) : (
          <ul className="divide-y divide-border">
            {(members.data ?? []).map((member) => (
              <li
                key={member.id}
                className="flex flex-wrap items-center justify-between gap-3 py-3"
              >
                <div className="min-w-0">
                  <p className="truncate text-small font-bold text-ink">
                    {member.email}
                  </p>
                  <p className="truncate text-micro text-muted">
                    {member.email_verified_at
                      ? member.last_login_at
                        ? `Last signed in ${relativeTime(member.last_login_at)}`
                        : "Never signed in"
                      : // The most common reason "I can't sign in" reaches
                        // support, so it is said plainly rather than implied.
                        "Invite not accepted yet"}
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <div className="w-[13rem]">
                    <Select
                      label="Role"
                      value={member.role}
                      onChange={(next) =>
                        act(member.id, () => fleetApi.setRole(member.id, next))
                      }
                      options={ROLES.map((r) => ({ value: r.value, label: r.label.split(" — ")[0] }))}
                    />
                  </div>
                  <ConfirmAction
                    label="Remove"
                    confirmLabel="Yes, remove them"
                    tone="danger"
                    consequence="They are signed out immediately, on their next request — not whenever their session would have expired."
                    busy={busy === `rm-${member.id}`}
                    armed={armed === `rm-${member.id}`}
                    onArmedChange={(on) => setArmed(on ? `rm-${member.id}` : null)}
                    onConfirm={() =>
                      act(`rm-${member.id}`, () => fleetApi.removeMember(member.id))
                    }
                  />
                </div>
              </li>
            ))}
          </ul>
        )}
      </Panel>

      <Panel
        title="Where you are signed in"
        description="Every browser holding a live session for your account. End one you do not recognise — it stops working on its very next request."
      >
        {(sessions.data ?? []).length === 0 ? (
          <EmptyState
            icon="shield"
            title="Only this one"
            body="You have no other browsers signed in."
          />
        ) : (
          <ul className="divide-y divide-border">
            {(sessions.data ?? []).map((session) => (
              <li
                key={session.id}
                className="flex flex-wrap items-center justify-between gap-3 py-3"
              >
                <div className="min-w-0">
                  <p className="truncate text-small font-bold text-ink">
                    {session.user_agent ?? "Unknown browser"}
                  </p>
                  <p className="truncate text-micro text-muted">
                    <span className="font-mono">{session.token_prefix}…</span> ·
                    started {relativeTime(session.created_at)}
                    {session.last_seen_at
                      ? ` · last seen ${relativeTime(session.last_seen_at)}`
                      : ""}
                  </p>
                </div>
                <Button
                  variant="secondary"
                  busy={busy === `sess-${session.id}`}
                  onClick={() =>
                    act(
                      `sess-${session.id}`,
                      () => fleetApi.revokeSession(session.id),
                      sessions.refresh,
                    )
                  }
                >
                  End it
                </Button>
              </li>
            ))}
          </ul>
        )}
      </Panel>
    </div>
  );
}
