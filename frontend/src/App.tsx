import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { ProtectedRoute } from "./components/ProtectedRoute";
import { AuthProvider, useAuth } from "./context/AuthContext";
import { ThemeProvider } from "./context/ThemeContext";
import { AccountDetailPage } from "./pages/AccountDetailPage";
import { AdminAccountsPage } from "./pages/AdminAccountsPage";
import { AdminAuditLogsPage } from "./pages/AdminAuditLogsPage";
import { DashboardPage } from "./pages/DashboardPage";
import { LoginPage } from "./pages/LoginPage";
import { RegisterPage } from "./pages/RegisterPage";
import { TransferPage } from "./pages/TransferPage";

function FallbackRedirect() {
  const { user, isLoading } = useAuth();

  if (isLoading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50 dark:bg-slate-950">
        <div className="text-sm font-medium text-slate-600 dark:text-slate-400">
          Loading...
        </div>
      </div>
    );
  }

  if (!user) {
    return <Navigate to="/login" replace />;
  }

  return (
    <Navigate to={user.role === "admin" ? "/admin" : "/dashboard"} replace />
  );
}

export function App() {
  return (
    <ThemeProvider>
      <AuthProvider>
        <BrowserRouter>
          <Routes>
            <Route path="/login" element={<LoginPage />} />
            <Route path="/register" element={<RegisterPage />} />

            <Route element={<ProtectedRoute allowedRole="customer" />}>
              <Route path="/dashboard" element={<DashboardPage />} />
              <Route
                path="/accounts/:accountId"
                element={<AccountDetailPage />}
              />
              <Route path="/transfers" element={<TransferPage />} />
            </Route>

            <Route element={<ProtectedRoute allowedRole="admin" />}>
              <Route path="/admin" element={<AdminAccountsPage />} />
              <Route
                path="/admin/audit-logs"
                element={<AdminAuditLogsPage />}
              />
            </Route>

            <Route path="*" element={<FallbackRedirect />} />
          </Routes>
        </BrowserRouter>
      </AuthProvider>
    </ThemeProvider>
  );
}

export default App;
