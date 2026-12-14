import { Routes, Route, Navigate } from "react-router-dom";
import ProtectedRoute from "./ProtectedRoute";
import AppLayout from "./components/AppLayout";
import Landing from "./pages/Landing";
import Dashboard from "./pages/Dashboard";
import Wallets from "./pages/Wallets";
import WalletDetail from "./pages/WalletDetail";
import BeneficiaryDetail from "./pages/BeneficiaryDetail";
import Rules from "./pages/Rules";
import SplitDetail from "./pages/SplitDetail";
import Transactions from "./pages/Transactions";
import Kyc from "./pages/Kyc";
import AdminLayout from "./components/AdminLayout";
import AdminLogin from "./pages/admin/AdminLogin";
import AdminOverview from "./pages/admin/AdminOverview";
import AdminUsers from "./pages/admin/AdminUsers";
import AdminUserDetail from "./pages/admin/AdminUserDetail";
import AdminTools from "./pages/admin/AdminTools";
import AdminSettings from "./pages/admin/AdminSettings";
import AdminAdmins from "./pages/admin/AdminAdmins";
import AdminSalaryPayments from "./pages/admin/AdminSalaryPayments";
import Profile from "./pages/Profile";

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<Landing />} />

      {/* Every page inside here needs a logged-in user and shares the top bar */}
      <Route element={<ProtectedRoute><AppLayout /></ProtectedRoute>}>
        <Route path="/dashboard" element={<Dashboard />} />
        <Route path="/wallets" element={<Wallets />} />
        <Route path="/wallets/:id" element={<WalletDetail />} />
        <Route path="/beneficiaries" element={<Navigate to="/wallets?tab=beneficiaries" replace />} />
        <Route path="/beneficiaries/:id" element={<BeneficiaryDetail />} />
        <Route path="/rules" element={<Rules />} />
        <Route path="/rules/new" element={<Rules />} />
        <Route path="/rules/:id/edit" element={<Rules />} />
        <Route path="/splits/:id" element={<SplitDetail />} />
        <Route path="/transactions" element={<Transactions />} />
        <Route path="/kyc" element={<Kyc />} />
        <Route path="/profile" element={<Profile />} />
      </Route>

      {/* Admin area: its own sign-in page and its own sidebar frame (admins only) */}
      <Route path="/admin/login" element={<AdminLogin />} />
      <Route path="/admin" element={<AdminLayout />}>
        <Route index element={<AdminOverview />} />
        <Route path="users" element={<AdminUsers />} />
        <Route path="users/:id" element={<AdminUserDetail />} />
        <Route path="reviews" element={<AdminTools />} />
        <Route path="admins" element={<AdminAdmins />} />
        <Route path="salary-payments" element={<AdminSalaryPayments />} />
        <Route path="settings" element={<AdminSettings />} />
      </Route>

      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
