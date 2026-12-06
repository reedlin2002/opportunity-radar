import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { StrictMode, Suspense, lazy } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Route, Routes } from "react-router";
import { Toaster } from "sonner";
import { AppShell } from "./components/AppShell";
import { LoadingRows } from "./components/common";
import { TooltipProvider } from "./components/ui";
import { ApiError } from "./lib/api";
import "./styles/index.css";

const OverviewPage = lazy(() => import("./features/overview/OverviewPage"));
const SignalsPage = lazy(() => import("./features/signals/SignalsPage"));
const PainPointsPage = lazy(() => import("./features/pain/PainPointsPage"));
const PainPointDetailPage = lazy(() => import("./features/pain/PainPointDetailPage"));
const OpportunitiesPage = lazy(() => import("./features/opportunities/OpportunitiesPage"));
const OpportunityDetailPage = lazy(() => import("./features/opportunities/OpportunityDetailPage"));
const StartupsPage = lazy(() => import("./features/startups/StartupsPage"));
const TechnologyPage = lazy(() => import("./features/technology/TechnologyPage"));
const WatchlistPage = lazy(() => import("./features/watchlist/WatchlistPage"));
const ReportsPage = lazy(() => import("./features/reports/ReportsPage"));
const WorkspacePage = lazy(() => import("./features/workspace/WorkspacePage"));
const SourcesPage = lazy(() => import("./features/sources/SourcesPage"));
const SettingsPage = lazy(() => import("./features/settings/SettingsPage"));
const IntegrationsPage = lazy(() => import("./features/integrations/IntegrationsPage"));
const HelpPage = lazy(() => import("./features/help/HelpPage"));
const NotFoundPage = lazy(() => import("./features/NotFoundPage"));

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 20_000,
      refetchOnWindowFocus: false,
      retry: (count, error) => !(error instanceof ApiError && error.status >= 400 && error.status < 500) && count < 2,
    },
  },
});

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <TooltipProvider>
        <BrowserRouter>
          <AppShell>
            <Suspense fallback={<LoadingRows rows={8} />}>
              <Routes>
                <Route path="/" element={<OverviewPage />} />
                <Route path="/signals" element={<SignalsPage />} />
                <Route path="/pain-points" element={<PainPointsPage />} />
                <Route path="/pain-points/:id" element={<PainPointDetailPage />} />
                <Route path="/opportunities" element={<OpportunitiesPage />} />
                <Route path="/opportunities/:id" element={<OpportunityDetailPage />} />
                <Route path="/startups" element={<StartupsPage />} />
                <Route path="/technology" element={<TechnologyPage />} />
                <Route path="/watchlist" element={<WatchlistPage />} />
                <Route path="/reports" element={<ReportsPage />} />
                <Route path="/workspace" element={<WorkspacePage />} />
                <Route path="/sources" element={<SourcesPage />} />
                <Route path="/settings" element={<SettingsPage />} />
                <Route path="/integrations" element={<IntegrationsPage />} />
                <Route path="/help" element={<HelpPage />} />
                <Route path="*" element={<NotFoundPage />} />
              </Routes>
            </Suspense>
          </AppShell>
        </BrowserRouter>
        <Toaster
          position="bottom-right"
          toastOptions={{ className: "!bg-elevated !text-fg !border-border !text-[13.5px]" }}
          containerAriaLabel="通知訊息"
        />
      </TooltipProvider>
    </QueryClientProvider>
  </StrictMode>,
);
