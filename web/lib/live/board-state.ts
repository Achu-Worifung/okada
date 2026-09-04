/**
 * How a live event changes the board.
 *
 * A pure reducer, deliberately separated from the socket and the rendering.
 * The board is the screen a dispatcher stares at all day, and the ways it can
 * be subtly wrong — a dot that stops moving, a rider who signs off and lingers,
 * a job whose status is stale — are all reducer bugs. Pulled out here, they are
 * testable without a socket, a map or a browser.
 */

import type { FleetEvent } from "@/lib/live/use-fleet-socket";

export type BoardRider = {
  user_id: string;
  name: string | null;
  phone: string | null;
  vehicle: string | null;
  lat: number;
  lng: number;
  /** Null means idle — the most useful fact on the board. */
  delivery_id: string | null;
};

export type BoardJob = {
  id: string;
  status: string;
  pickup_address: string;
  pickup_lat: number;
  pickup_lng: number;
  dropoff_address: string;
  recipient_name: string;
  rider_id: string | null;
  rider_name: string | null;
  created_at: string;
};

export type BoardState = {
  riders: BoardRider[];
  jobs: BoardJob[];
  live_positions: boolean;
};

export const EMPTY_BOARD: BoardState = {
  riders: [],
  jobs: [],
  live_positions: false,
};

/**
 * Apply one event.
 *
 * Returns the same object when nothing changed, so React can skip a render —
 * which matters at sixty riders heartbeating, where most events move one dot
 * and touch nothing else.
 */
export function applyEvent(state: BoardState, event: FleetEvent): BoardState {
  switch (event.type) {
    case "rider_location": {
      const index = state.riders.findIndex((r) => r.user_id === event.rider_id);
      if (index === -1) {
        // A rider we have not seen: they came online since the last full read.
        // Added with what the event carries; the next poll fills in their name.
        return {
          ...state,
          riders: [
            ...state.riders,
            {
              user_id: event.rider_id,
              name: null,
              phone: null,
              vehicle: null,
              lat: event.lat,
              lng: event.lng,
              delivery_id: event.delivery_id,
            },
          ],
        };
      }
      const rider = state.riders[index];
      if (
        rider.lat === event.lat &&
        rider.lng === event.lng &&
        rider.delivery_id === event.delivery_id
      ) {
        return state; // a heartbeat from somebody who has not moved
      }
      const riders = [...state.riders];
      riders[index] = {
        ...rider,
        lat: event.lat,
        lng: event.lng,
        delivery_id: event.delivery_id,
      };
      return { ...state, riders };
    }

    case "rider_presence": {
      if (event.online) return state; // their first heartbeat adds them
      // Signing off removes the dot immediately rather than waiting for the
      // presence key to age out. A stale dot is worse than no dot: it is a
      // rider a dispatcher will try to give work to.
      const riders = state.riders.filter((r) => r.user_id !== event.rider_id);
      return riders.length === state.riders.length ? state : { ...state, riders };
    }

    case "event": {
      const index = state.jobs.findIndex((j) => j.id === event.delivery_id);
      if (index === -1) return state; // a job outside the open set we hold
      const job = state.jobs[index];
      if (job.status === event.status && job.rider_id === event.rider_id) {
        return state;
      }
      const jobs = [...state.jobs];
      jobs[index] = { ...job, status: event.status, rider_id: event.rider_id };
      // A job that reached a terminal state leaves the board: it is no longer
      // something a dispatcher can act on, and leaving it there is how a board
      // fills with yesterday's work.
      const done = ["delivered", "cancelled", "expired"].includes(event.status);
      return { ...state, jobs: done ? jobs.filter((j) => j.id !== job.id) : jobs };
    }

    default:
      return state;
  }
}
