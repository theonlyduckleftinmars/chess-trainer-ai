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
import { SignedInOnly } from "@/components/SignedInOnly";
import { TopBar } from "@/components/TopBar";
import { GamesPage } from "@/games/GamesPage";
import { LandingPage } from "@/landing/LandingPage";
import { WelcomePage } from "@/onboarding/WelcomePage";
import { SettingsPage } from "@/settings/SettingsPage";

function RootLayout() {
  return (
    <>
      <TopBar />
      <main className="mx-auto max-w-2xl p-6">
        <Outlet />
      </main>
    </>
  );
}

const rootRoute = createRootRoute({ component: RootLayout });

function sendSignedInToGames() {
  if (isSignedIn()) throw redirect({ to: "/games" });
}

const signedInRoute = createRoute({
  getParentRoute: () => rootRoute,
  id: "signed-in",
  beforeLoad: ({ location }) => {
    if (!isSignedIn()) {
      throw redirect({ to: "/sign-in", search: { redirect: location.href } });
    }
  },
  component: SignedInOnly,
});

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
    const user = data.session?.user;
    if (!user?.email) throw redirect({ to: "/forgot-password" });
    return { user: { id: user.id, email: user.email } };
  },
  component: ResetPasswordPage,
});

const gamesRoute = createRoute({
  getParentRoute: () => signedInRoute,
  path: "/games",
  component: GamesPage,
});

const welcomeRoute = createRoute({
  getParentRoute: () => signedInRoute,
  path: "/welcome",
  component: WelcomePage,
});

const settingsRoute = createRoute({
  getParentRoute: () => signedInRoute,
  path: "/settings",
  beforeLoad: async () => {
    const { data } = await auth.getSession();
    const email = data.session?.user.email;
    if (!email) throw redirect({ to: "/forgot-password" });
    return { email };
  },
  component: SettingsPage,
});

const routeTree = rootRoute.addChildren([
  indexRoute,
  signUpRoute,
  signInRoute,
  forgotPasswordRoute,
  callbackRoute,
  resetPasswordRoute,
  signedInRoute.addChildren([gamesRoute, welcomeRoute, settingsRoute]),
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
    accountDeleted?: boolean;
  }
}

declare module "@tanstack/react-router" {
  interface Register {
    router: ReturnType<typeof createAppRouter>;
  }
}
