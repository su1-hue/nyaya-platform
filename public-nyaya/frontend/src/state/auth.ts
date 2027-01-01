/**
 * Auth session state (zustand).
 *
 * The session itself lives in the HttpOnly `nl_session` cookie — this store
 * only mirrors the `/users/me` payload so the shell and guards can react
 * without refetching. `refresh()` is the single source of truth for
 * "who am I"; a 401 clears the store (the cookie is dead server-side).
 */

import { create } from "zustand";

import { api, ApiError } from "../api/client";
import type { MeResponse } from "../api/types";

interface AuthState {
  status: "loading" | "authenticated" | "anonymous";
  me: MeResponse | null;
  /** Populate from the API; clears state on 401. */
  refresh: () => Promise<void>;
  /** Drop local state after a logout / logout-all. */
  clear: () => void;
}

export const useAuthStore = create<AuthState>((set) => ({
  status: "loading",
  me: null,

  refresh: async () => {
    try {
      const me = await api.me();
      set({ status: "authenticated", me });
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        set({ status: "anonymous", me: null });
      } else {
        // Transient failure (network, 5xx): keep whatever we had.
        set((s) => ({ status: s.me ? "authenticated" : "anonymous" }));
      }
    }
  },

  clear: () => set({ status: "anonymous", me: null }),
}));
