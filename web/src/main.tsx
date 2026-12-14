import "@/lib/zodConfig";
import { QueryClientProvider } from "@tanstack/react-query";
import { RouterProvider } from "@tanstack/react-router";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { watchSession } from "@/auth/session";
import { MotionProvider } from "@/lib/MotionProvider";
import { createQueryClient } from "@/lib/queryClient";
import { createAppRouter } from "@/router";
import "./index.css";

const root = document.getElementById("root");
if (!root) {
  throw new Error("Missing #root element in index.html");
}

const queryClient = createQueryClient();

void watchSession(queryClient).then(() =>
  createRoot(root).render(
    <StrictMode>
      <MotionProvider>
        <QueryClientProvider client={queryClient}>
          <RouterProvider router={createAppRouter(queryClient)} />
        </QueryClientProvider>
      </MotionProvider>
    </StrictMode>,
  ),
);
