import type { ReactNode } from "react";
import { BrowserRouter, Link, Navigate, Route, Routes } from "react-router-dom";
import { Spinner } from "./components/ui";
import { AuthProvider, useAuth } from "./hooks/useAuth";
import { ToastProvider } from "./hooks/useToast";
import DashboardLayout from "./layouts/DashboardLayout";
import AssistantPage from "./pages/AssistantPage";
import { LoginPage, RegisterPage } from "./pages/AuthPages";
import KnowledgeBasePage from "./pages/KnowledgeBasePage";
import LandingPage from "./pages/LandingPage";
import OverviewPage from "./pages/OverviewPage";
import PublicAssistantPage from "./pages/PublicAssistantPage";
import UsagePage from "./pages/UsagePage";

function RequireAuth({ children }: { children: ReactNode }) {
  const { user, loading } = useAuth();
  if (loading) return <div className="flex h-screen items-center justify-center text-slate-400"><Spinner /></div>;
  return user ? <>{children}</> : <Navigate to="/login" replace />;
}

function GuestOnly({ children }: { children: ReactNode }) {
  const { user, loading } = useAuth();
  if (loading) return null;
  return user ? <Navigate to="/dashboard" replace /> : <>{children}</>;
}

function NotFound() {
  return (
    <div className="flex h-screen flex-col items-center justify-center gap-3 text-center">
      <p className="text-lg font-semibold text-slate-800">Page not found</p>
      <Link to="/" className="text-sm font-medium text-indigo-600 hover:underline">Go home</Link>
    </div>
  );
}

export default function App() {
  return (
    <BrowserRouter>
      <ToastProvider>
        <Routes>
          {/* Public visitor chat: deliberately outside AuthProvider, so the dashboard session is never touched. */}
          <Route path="/assistant/:token" element={<PublicAssistantPage />} />
          <Route
            path="*"
            element={
              <AuthProvider>
                <Routes>
                  <Route path="/" element={<LandingPage />} />
                  <Route path="/login" element={<GuestOnly><LoginPage /></GuestOnly>} />
                  <Route path="/register" element={<GuestOnly><RegisterPage /></GuestOnly>} />
                  <Route path="/dashboard" element={<RequireAuth><DashboardLayout /></RequireAuth>}>
                    <Route index element={<OverviewPage />} />
                    <Route path="knowledge-base" element={<KnowledgeBasePage />} />
                    <Route path="assistant" element={<AssistantPage />} />
                    <Route path="usage" element={<UsagePage />} />
                  </Route>
                  <Route path="*" element={<NotFound />} />
                </Routes>
              </AuthProvider>
            }
          />
        </Routes>
      </ToastProvider>
    </BrowserRouter>
  );
}
