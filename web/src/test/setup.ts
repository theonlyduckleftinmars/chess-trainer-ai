import { cleanup } from "@testing-library/react";
import { afterEach, vi } from "vitest";

vi.mock("@/auth/client", () => ({
  storageKey: "supabase.auth.token",
  auth: {
    getSession: vi.fn(),
    onAuthStateChange: vi.fn(() => ({
      data: { subscription: { unsubscribe: vi.fn() } },
    })),
    signUp: vi.fn(),
    signInWithPassword: vi.fn(),
    resend: vi.fn(),
    resetPasswordForEmail: vi.fn(),
    signOut: vi.fn(),
    verifyOtp: vi.fn(),
    updateUser: vi.fn(),
  },
  confirmationAuth: {
    verifyOtp: vi.fn(),
    signOut: vi.fn(),
  },
}));

window.scrollTo = () => undefined;

afterEach(cleanup);
