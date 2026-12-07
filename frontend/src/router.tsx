import { Suspense, lazy } from "react";
import type { ReactNode } from "react";
import { Navigate, createBrowserRouter } from "react-router-dom";
import { AppShell } from "@/components/layout/AppShell";
import { SkeletonCard } from "@/components/shared/SkeletonCard";

const HomePage = lazy(() => import("@/pages/HomePage"));
const FootballPage = lazy(() => import("@/pages/FootballPage"));
const NbaPage = lazy(() => import("@/pages/NbaPage"));
const ReportsPage = lazy(() => import("@/pages/ReportsPage"));
const PlayersPage = lazy(() => import("@/pages/PlayersPage"));
const SimulatorPage = lazy(() => import("@/pages/SimulatorPage"));
const StandingsPage = lazy(() => import("@/pages/StandingsPage"));

function PageFallback() {
  return (
    <div className="grid gap-4 md:grid-cols-2">
      <SkeletonCard />
      <SkeletonCard />
    </div>
  );
}

function withSuspense(node: ReactNode) {
  return <Suspense fallback={<PageFallback />}>{node}</Suspense>;
}

export const router = createBrowserRouter([
  {
    path: "/",
    element: <AppShell />,
    children: [
      { index: true, element: withSuspense(<HomePage />) },
      { path: "football", element: withSuspense(<FootballPage />) },
      { path: "nba", element: withSuspense(<NbaPage />) },
      { path: "reports", element: withSuspense(<ReportsPage />) },
      { path: "players", element: withSuspense(<PlayersPage />) },
      { path: "simulator", element: withSuspense(<SimulatorPage />) },
      { path: "standings", element: withSuspense(<StandingsPage />) },
      { path: "*", element: <Navigate to="/" replace /> },
    ],
  },
]);
