import { describe, expect, it } from "vitest";
import { applyEvent, type BoardJob, type BoardRider, type BoardState } from "./board-state";

/**
 * The board is the screen a dispatcher stares at all day, and every way it can
 * be subtly wrong lives in this reducer: a dot that stops moving, a rider who
 * signs off and lingers, a job that stays on the board after it is done.
 */

const rider = (over: Partial<BoardRider> = {}): BoardRider => ({
  user_id: "r1",
  name: "Kofi",
  phone: "+233201110001",
  vehicle: "Honda ACE",
  lat: 5.55,
  lng: -0.18,
  delivery_id: null,
  ...over,
});

const job = (over: Partial<BoardJob> = {}): BoardJob => ({
  id: "j1",
  status: "pending",
  pickup_address: "Osu",
  pickup_lat: 5.55,
  pickup_lng: -0.18,
  dropoff_address: "East Legon",
  recipient_name: "Ama",
  rider_id: null,
  rider_name: null,
  created_at: "2026-09-04T08:00:00Z",
  ...over,
});

const board = (over: Partial<BoardState> = {}): BoardState => ({
  riders: [rider()],
  jobs: [job()],
  live_positions: true,
  ...over,
});

describe("rider_location", () => {
  it("moves exactly one dot", () => {
    const state = board({ riders: [rider(), rider({ user_id: "r2" })] });
    const next = applyEvent(state, {
      type: "rider_location",
      rider_id: "r1",
      lat: 5.6,
      lng: -0.2,
      delivery_id: null,
    });

    expect(next.riders[0].lat).toBe(5.6);
    expect(next.riders[1]).toBe(state.riders[1]); // untouched, same reference
    expect(next.jobs).toBe(state.jobs);
  });

  it("returns the same state for a heartbeat from somebody who has not moved", () => {
    // Identity, not equality. At sixty riders heartbeating this is the
    // difference between a board that renders constantly and one that does not.
    const state = board();
    const next = applyEvent(state, {
      type: "rider_location",
      rider_id: "r1",
      lat: 5.55,
      lng: -0.18,
      delivery_id: null,
    });
    expect(next).toBe(state);
  });

  it("adds a rider who came online since the last full read", () => {
    const next = applyEvent(board(), {
      type: "rider_location",
      rider_id: "new",
      lat: 5.7,
      lng: -0.1,
      delivery_id: null,
    });
    expect(next.riders).toHaveLength(2);
    expect(next.riders[1].user_id).toBe("new");
  });

  it("tracks a rider picking up a job", () => {
    // Idle versus busy is what the map draws differently, so this transition
    // has to land or the board shows free riders who are not.
    const next = applyEvent(board(), {
      type: "rider_location",
      rider_id: "r1",
      lat: 5.55,
      lng: -0.18,
      delivery_id: "j1",
    });
    expect(next.riders[0].delivery_id).toBe("j1");
  });
});

describe("rider_presence", () => {
  it("removes a rider who signed off, immediately", () => {
    // A stale dot is worse than no dot: it is a rider a dispatcher will try to
    // give work to.
    const next = applyEvent(board(), {
      type: "rider_presence",
      rider_id: "r1",
      online: false,
    });
    expect(next.riders).toHaveLength(0);
  });

  it("leaves coming online to the first heartbeat, which carries a position", () => {
    const state = board();
    const next = applyEvent(state, {
      type: "rider_presence",
      rider_id: "r2",
      online: true,
    });
    expect(next).toBe(state);
  });

  it("ignores a sign-off for somebody who is not on the board", () => {
    const state = board();
    expect(applyEvent(state, {
      type: "rider_presence",
      rider_id: "ghost",
      online: false,
    })).toBe(state);
  });
});

describe("event", () => {
  it("patches a job in place without touching the riders", () => {
    const state = board();
    const next = applyEvent(state, {
      type: "event",
      delivery_id: "j1",
      status: "accepted",
      rider_id: "r1",
      note: null,
      created_at: null,
    });
    expect(next.jobs[0].status).toBe("accepted");
    expect(next.jobs[0].rider_id).toBe("r1");
    expect(next.riders).toBe(state.riders);
  });

  it("takes a finished job off the board", () => {
    // Otherwise the board fills with yesterday's work and stops being a list
    // of things anybody can act on.
    for (const status of ["delivered", "cancelled", "expired"]) {
      const next = applyEvent(board(), {
        type: "event",
        delivery_id: "j1",
        status,
        rider_id: "r1",
        note: null,
        created_at: null,
      });
      expect(next.jobs, status).toHaveLength(0);
    }
  });

  it("keeps an unassigned job on the board", () => {
    // The unassign case: a job going back to PENDING is the one a dispatcher
    // most needs to still see.
    const state = board({ jobs: [job({ status: "accepted", rider_id: "r1" })] });
    const next = applyEvent(state, {
      type: "event",
      delivery_id: "j1",
      status: "pending",
      rider_id: null,
      note: "Unassigned by dispatcher",
      created_at: null,
    });
    expect(next.jobs).toHaveLength(1);
    expect(next.jobs[0].rider_id).toBeNull();
  });

  it("ignores an event for a job outside the open set", () => {
    const state = board();
    expect(applyEvent(state, {
      type: "event",
      delivery_id: "unknown",
      status: "delivered",
      rider_id: null,
      note: null,
      created_at: null,
    })).toBe(state);
  });
});
