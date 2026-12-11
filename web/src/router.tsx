import type { QueryClient } from "@tanstack/react-query";
import {
  createRootRouteWithContext,
  createRoute,
  createRouter,
  lazyRouteComponent,
  Outlet,
  redirect,
  useMatches,
} from "@tanstack/react-router";
import { z } from "zod";
import { CallbackPage } from "@/auth/CallbackPage";
import { takeEmailLink } from "@/auth/emailLink";
import { ForgotPasswordPage } from "@/auth/ForgotPasswordPage";
import { ResetPasswordPage } from "@/auth/ResetPasswordPage";
import { isSignedIn } from "@/auth/session";
import { SignInPage } from "@/auth/SignInPage";
import { SignUpPage } from "@/auth/SignUpPage";
import { BotGamesPage } from "@/botGames/BotGamesPage";
import { Footer } from "@/components/Footer";
import { ErrorPage, NotFoundPage } from "@/components/StatusPages";
import { SignedInOnly } from "@/components/SignedInOnly";
import { TopBar } from "@/components/TopBar";
import { GamesPage } from "@/games/GamesPage";
import { LandingPage } from "@/landing/LandingPage";
import { gamesSearchSchema, repertoireFilterSchema } from "@/lib/gameFilter";
import { puzzleFilterSchema } from "@/lib/puzzles";
import { cn, frame } from "@/lib/utils";
import { hasAccountAndGoal } from "@/onboarding/firstPage";
import { WelcomePage } from "@/onboarding/WelcomePage";
import { RepertoirePage } from "@/repertoire/RepertoirePage";
import { LichessReturnPage } from "@/settings/LichessReturnPage";
import {
  LICHESS_RETURN_PATH,
  signInReturnAddress,
  takeLichessReturn,
} from "@/settings/lichessReturn";
import { SettingsPage } from "@/settings/SettingsPage";
import { WeaknessesPage } from "@/weaknesses/WeaknessesPage";

declare module "@tanstack/react-router" {
  interface StaticDataRouteOption {
    wide?: boolean;
    bleed?: boolean;
  }
}

const pageFrame = (wide: boolean) => cn("pt-6 pb-16 sm:pt-8", frame(wide));

function FramedErrorPage() {
  return (
    <div className={pageFrame(true)}>
      <ErrorPage />
    </div>
  );
}

function RootLayout() {
  const wide = useMatches({
    select: (matches) => matches.some((match) => match.staticData.wide),
  });
  const bleed = useMatches({
    select: (matches) => matches.some((match) => match.staticData.bleed),
  });
  return (
    <>
      <TopBar wide={wide} />
      <main
        className={cn("min-h-[calc(100lvh-3.5rem)]", !bleed && pageFrame(wide))}
      >
        <Outlet />
      </main>
      <Footer wide={wide} />
    </>
  );
}

const rootRoute = createRootRouteWithContext<{ queryClient: QueryClient }>()({
  component: RootLayout,
});

function sendSignedInToGames() {
  if (isSignedIn()) throw redirect({ to: "/games" });
}

const signedInRoute = createRoute({
  getParentRoute: () => rootRoute,
  id: "signed-in",
  beforeLoad: ({ location }) => {
    if (!isSignedIn()) {
      throw redirect({
        to: "/sign-in",
        search: { redirect: signInReturnAddress(location) },
      });
    }
  },
  component: SignedInOnly,
});

const indexRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/",
  staticData: { wide: true, bleed: true },
  beforeLoad: sendSignedInToGames,
  component: LandingPage,
  errorComponent: FramedErrorPage,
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
  gcTime: 0,
  component: CallbackPage,
});

const resetPasswordRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/reset-password",
  component: ResetPasswordPage,
});

const gamesRoute = createRoute({
  getParentRoute: () => signedInRoute,
  path: "/games",
  validateSearch: gamesSearchSchema,
  component: GamesPage,
});

const reviewRoute = createRoute({
  getParentRoute: () => signedInRoute,
  path: "/games/$gameId",
  staticData: { wide: true },
  component: lazyRouteComponent(
    () => import("@/review/ReviewPage"),
    "ReviewPage",
  ),
  pendingComponent: () => <p role="status">Loading...</p>,
});

const repertoireRoute = createRoute({
  getParentRoute: () => signedInRoute,
  path: "/repertoire",
  validateSearch: repertoireFilterSchema,
  component: RepertoirePage,
});

const weaknessesRoute = createRoute({
  getParentRoute: () => signedInRoute,
  path: "/weaknesses",
  validateSearch: repertoireFilterSchema,
  component: WeaknessesPage,
});

const puzzlesRoute = createRoute({
  getParentRoute: () => signedInRoute,
  path: "/puzzles",
  validateSearch: puzzleFilterSchema,
  staticData: { wide: true },
  component: lazyRouteComponent(
    () => import("@/puzzles/PuzzlesPage"),
    "PuzzlesPage",
  ),
  pendingComponent: () => <p role="status">Loading...</p>,
});

const botGamesRoute = createRoute({
  getParentRoute: () => signedInRoute,
  path: "/bot-games",
  component: BotGamesPage,
});

const botGameRoute = createRoute({
  getParentRoute: () => signedInRoute,
  path: "/bot-games/$botGameId",
  staticData: { wide: true },
  component: lazyRouteComponent(
    () => import("@/botGames/BotGamePage"),
    "BotGamePage",
  ),
  pendingComponent: () => <p role="status">Loading...</p>,
});

const welcomeRoute = createRoute({
  getParentRoute: () => signedInRoute,
  path: "/welcome",
  beforeLoad: async ({ context }) => {
    if (await hasAccountAndGoal(context.queryClient)) {
      throw redirect({ to: "/games" });
    }
  },
  component: WelcomePage,
});

const settingsRoute = createRoute({
  getParentRoute: () => signedInRoute,
  path: "/settings",
  component: SettingsPage,
});

const lichessReturnRoute = createRoute({
  getParentRoute: () => signedInRoute,
  path: LICHESS_RETURN_PATH,
  loader: ({ location }) => takeLichessReturn(location.searchStr),
  gcTime: 0,
  component: LichessReturnPage,
});

const routeTree = rootRoute.addChildren([
  indexRoute,
  signUpRoute,
  signInRoute,
  forgotPasswordRoute,
  callbackRoute,
  resetPasswordRoute,
  signedInRoute.addChildren([
    gamesRoute,
    reviewRoute,
    repertoireRoute,
    weaknessesRoute,
    puzzlesRoute,
    botGamesRoute,
    botGameRoute,
    welcomeRoute,
    settingsRoute,
    lichessReturnRoute,
  ]),
]);

export function createAppRouter(queryClient: QueryClient) {
  return createRouter({
    routeTree,
    context: { queryClient },
    defaultNotFoundComponent: NotFoundPage,
    defaultErrorComponent: ErrorPage,
  });
}

declare module "@tanstack/history" {
  interface HistoryState {
    passwordChanged?: boolean;
    accountDeleted?: boolean;
    lichessVerify?: string | false;
  }
}

declare module "@tanstack/react-router" {
  interface Register {
    router: ReturnType<typeof createAppRouter>;
  }
}
