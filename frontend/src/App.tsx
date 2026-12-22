import { lazy, Suspense } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AdminLayout } from "./components/AdminLayout";
import { ProtectedRoute } from "./components/ProtectedRoute";
import { StudentLayout } from "./components/StudentLayout";
import { AuthProvider } from "./context/AuthContext";
import { useAuth } from "./context/useAuth";
import { ThemeProvider } from "./context/ThemeContext";
import { ForgotPasswordPage } from "./pages/auth/ForgotPasswordPage";
import { LoginPage } from "./pages/auth/LoginPage";
import { RegisterPage } from "./pages/auth/RegisterPage";
import { ResetPasswordPage } from "./pages/auth/ResetPasswordPage";
const AdminAttemptsPage = lazy(() =>
  import("./pages/admin/AdminAttemptsPage").then((module) => ({
    default: module.AdminAttemptsPage,
  })),
);
const AdminCategoriesPage = lazy(() =>
  import("./pages/admin/AdminCategoriesPage").then((module) => ({
    default: module.AdminCategoriesPage,
  })),
);
const AdminDashboardPage = lazy(() =>
  import("./pages/admin/AdminDashboardPage").then((module) => ({
    default: module.AdminDashboardPage,
  })),
);
const AdminQuizEditorPage = lazy(() =>
  import("./pages/admin/AdminQuizEditorPage").then((module) => ({
    default: module.AdminQuizEditorPage,
  })),
);
const AdminQuizzesPage = lazy(() =>
  import("./pages/admin/AdminQuizzesPage").then((module) => ({
    default: module.AdminQuizzesPage,
  })),
);
const AdminUsersPage = lazy(() =>
  import("./pages/admin/AdminUsersPage").then((module) => ({
    default: module.AdminUsersPage,
  })),
);
const AttemptHistoryPage = lazy(() =>
  import("./pages/student/AttemptHistoryPage").then((module) => ({
    default: module.AttemptHistoryPage,
  })),
);
const DiscoverQuizzesPage = lazy(() =>
  import("./pages/student/DiscoverQuizzesPage").then((module) => ({
    default: module.DiscoverQuizzesPage,
  })),
);
const LeaderboardPage = lazy(() =>
  import("./pages/student/LeaderboardPage").then((module) => ({
    default: module.LeaderboardPage,
  })),
);
const QuizAttemptPage = lazy(() =>
  import("./pages/student/QuizAttemptPage").then((module) => ({
    default: module.QuizAttemptPage,
  })),
);
const QuizDetailsPage = lazy(() =>
  import("./pages/student/QuizDetailsPage").then((module) => ({
    default: module.QuizDetailsPage,
  })),
);
const StudentDashboardPage = lazy(() =>
  import("./pages/student/StudentDashboardPage").then((module) => ({
    default: module.StudentDashboardPage,
  })),
);
const AttemptResultPage = lazy(() =>
  import("./pages/student/AttemptResultPage").then((module) => ({
    default: module.AttemptResultPage,
  })),
);
const VerifyCertificatePage = lazy(() =>
  import("./pages/VerifyCertificatePage").then((module) => ({
    default: module.VerifyCertificatePage,
  })),
);

function LandingRedirect() {
  const { user, isLoading } = useAuth();
  if (isLoading) return <LoadingScreen />;
  if (!user) return <Navigate to="/login" replace />;
  return <Navigate to={user.role === "ADMIN" ? "/admin" : "/student"} replace />;
}

function LoadingScreen() {
  return (
    <main className="grid min-h-screen place-items-center bg-slate-950 text-slate-200">
      <div className="flex items-center gap-3 text-sm font-medium">
        <span className="h-2.5 w-2.5 animate-pulse rounded-full bg-cyan-400" />
        Loading your workspace
      </div>
    </main>
  );
}

function AdminRoutes() {
  return (
    <ProtectedRoute role="ADMIN">
      <AdminLayout />
    </ProtectedRoute>
  );
}

function AppRoutes() {
  return (
    <Routes>
      <Route path="/" element={<LandingRedirect />} />
      <Route path="/login" element={<LoginPage />} />
      <Route path="/register" element={<RegisterPage />} />
      <Route path="/forgot-password" element={<ForgotPasswordPage />} />
      <Route path="/reset-password" element={<ResetPasswordPage />} />
      <Route path="/verify" element={<VerifyCertificatePage />} />
      <Route path="/verify/:code" element={<VerifyCertificatePage />} />
      <Route path="/student" element={<ProtectedRoute role="STUDENT"><StudentLayout /></ProtectedRoute>}>
        <Route index element={<StudentDashboardPage />} />
        <Route path="quizzes" element={<DiscoverQuizzesPage />} />
        <Route path="quizzes/:quizId" element={<QuizDetailsPage />} />
        <Route path="attempts" element={<AttemptHistoryPage />} />
        <Route path="attempts/:attemptId" element={<QuizAttemptPage />} />
        <Route path="attempts/:attemptId/result" element={<AttemptResultPage />} />
        <Route path="leaderboard" element={<LeaderboardPage />} />
      </Route>
      <Route path="/admin" element={<AdminRoutes />}>
        <Route index element={<AdminDashboardPage />} />
        <Route path="users" element={<AdminUsersPage />} />
        <Route path="categories" element={<AdminCategoriesPage />} />
        <Route path="quizzes" element={<AdminQuizzesPage />} />
        <Route path="quizzes/new" element={<AdminQuizEditorPage />} />
        <Route path="quizzes/:quizId" element={<AdminQuizEditorPage />} />
        <Route path="attempts" element={<AdminAttemptsPage />} />
      </Route>
      <Route path="*" element={<LandingRedirect />} />
    </Routes>
  );
}

export default function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <ThemeProvider>
          <Suspense
            fallback={
              <div className="grid min-h-screen place-items-center bg-slate-950 text-sm text-slate-400">
                Loading workspace…
              </div>
            }
          >
            <AppRoutes />
          </Suspense>
        </ThemeProvider>
      </AuthProvider>
    </BrowserRouter>
  );
}
