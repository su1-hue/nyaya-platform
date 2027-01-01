import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { RouterProvider } from "react-router-dom";

import { useAuthStore } from "./state/auth";
import { router } from "./router";
import "./i18n";
import "./index.css";

// Hydrate the session once at boot (cookie is HttpOnly — the only way to
// learn who we are is GET /users/me; a 401 simply leaves us anonymous).
void useAuthStore.getState().refresh();

const queryClient = new QueryClient({
  defaultOptions: {
    queries: { retry: 1, staleTime: 30_000 },
  },
});

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <RouterProvider router={router} />
    </QueryClientProvider>
  </StrictMode>,
);
