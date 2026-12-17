import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AuthProvider } from "./context/AuthContext";
import { AppLayout } from "./layouts/AppLayout";
import { Admin } from "./pages/Admin";
import { AuthPage } from "./pages/AuthPage";
import { Dashboard } from "./pages/Dashboard";
import { Discrepancies } from "./pages/Discrepancies";
import { Reconciliation } from "./pages/Reconciliation";
import { RunDetail } from "./pages/RunDetail";
import { Uploads } from "./pages/Uploads";

export default function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/login" element={<AuthPage mode="login" />} />
          <Route path="/register" element={<AuthPage mode="register" />} />
          <Route element={<AppLayout />}>
            <Route index element={<Dashboard />} />
            <Route path="uploads" element={<Uploads />} />
            <Route path="reconciliation" element={<Reconciliation />} />
            <Route path="reconciliation/:id" element={<RunDetail />} />
            <Route path="discrepancies" element={<Discrepancies />} />
            <Route path="admin" element={<Admin />} />
          </Route>
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  );
}
