import {
  createRootRoute,
  createRoute,
  createRouter,
  Outlet,
  redirect,
} from "@tanstack/react-router";
import { z } from "zod";
import { auth } from "@/auth/client";
import { CallbackPage } from "@/auth/CallbackPage";
import { takeEmailLink } from "@/auth/emailLink";
import { ForgotPasswordPage } from "@/auth/ForgotPasswordPage";
import { ResetPasswordPage } from "@/auth/ResetPasswordPage";
import { isSignedIn } from "@/auth/session";
import { SignInPage } from "@/auth/SignInPage";
import { SignUpPage } from "@/auth/SignUpPage";
import { ErrorPage, NotFoundPage } from "@/components/StatusPages";
import { TopBar } from "@/components/TopBar";
import { GamesPage } from "@/games/GamesPage";
import { LandingPage } from "@/landing/LandingPage";

function RootLayout() {
  const { signedIn } = rootRoute.useRouteContext();
  return (
    <>
      <TopBar signedIn={signedIn} />
      <main className="mx-auto max-w-2xl p-6">
        <Outlet />
      </main>
    </>
  );
}

const rootRoute = createRootRoute({
  beforeLoad: async () => ({ signedIn: await isSignedIn() }),
  component: RootLayout,
});

function sendSignedInToGames({ context }: { context: { signedIn: boolean } }) {
  if (context.signedIn) throw redirect({ to: "/games" });
}

const indexRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/",
  beforeLoad: sendSignedInToGames,
  component: LandingPage,
});

const signUpRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/sign-up",
  beforeLoad: sendSignedInToGames,
  component: SignUpPage,
});

const signInRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/sign-in",
  validateSearch: z.object({
    redirect: z.string().optional().catch(undefined),
  }),
  beforeLoad: sendSignedInToGames,
  component: SignInPage,
});

const forgotPasswordRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/forgot-password",
  beforeLoad: sendSignedInToGames,
  component: ForgotPasswordPage,
});

const callbackRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/auth/callback",
  loader: ({ location }) => takeEmailLink(location.hash),
  component: CallbackPage,
});

const resetPasswordRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/reset-password",
  beforeLoad: async () => {
    const { data } = await auth.getSession();
    const email = data.session?.user.email;
    if (!email) throw redirect({ to: "/forgot-password" });
    return { email };
  },
  component: ResetPasswordPage,
});

const gamesRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/games",
  beforeLoad: ({ context, location }) => {
    if (!context.signedIn) {
      throw redirect({ to: "/sign-in", search: { redirect: location.href } });
    }
  },
  component: GamesPage,
});

const routeTree = rootRoute.addChildren([
  indexRoute,
  signUpRoute,
  signInRoute,
  forgotPasswordRoute,
  callbackRoute,
  resetPasswordRoute,
  gamesRoute,
]);

export function createAppRouter() {
  return createRouter({
    routeTree,
    defaultNotFoundComponent: NotFoundPage,
    defaultErrorComponent: ErrorPage,
  });
}

declare module "@tanstack/history" {
  interface HistoryState {
    passwordChanged?: boolean;
  }
}

declare module "@tanstack/react-router" {
  interface Register {
    router: ReturnType<typeof createAppRouter>;
  }
}
