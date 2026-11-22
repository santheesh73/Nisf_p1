import { lazy, Suspense } from "react";
import { Route, Routes } from "react-router-dom";
import AppLayout from "../components/layout/AppLayout.jsx";
import ProtectedRoute from "../components/auth/ProtectedRoute.jsx";
import ErrorBoundary from "../components/common/ErrorBoundary.jsx";
import Loader from "../components/common/Loader.jsx";

// Every page is its own chunk, loaded on first navigation.
const Dashboard = lazy(() => import("../pages/Dashboard.jsx"));
const GenerateText = lazy(() => import("../pages/GenerateText.jsx"));
const OptimizeText = lazy(() => import("../pages/OptimizeText.jsx"));
const JobProgress = lazy(() => import("../pages/JobProgress.jsx"));
const JobResult = lazy(() => import("../pages/JobResult.jsx"));
const ScoreOnly = lazy(() => import("../pages/ScoreOnly.jsx"));
const Templates = lazy(() => import("../pages/Templates.jsx"));
const Feedback = lazy(() => import("../pages/Feedback.jsx"));
const Settings = lazy(() => import("../pages/Settings.jsx"));
const History = lazy(() => import("../pages/History.jsx"));
const Login = lazy(() => import("../pages/Login.jsx"));
const Register = lazy(() => import("../pages/Register.jsx"));
const NotFound = lazy(() => import("../pages/NotFound.jsx"));

const PageFallback = () => (
  <div className="flex min-h-[40vh] items-center justify-center">
    <Loader label="Loading page" />
  </div>
);

export default function AppRoutes() {
  return (
    <ErrorBoundary>
      <Suspense fallback={<PageFallback />}>
        <Routes>
          <Route element={<AppLayout />}>
            <Route path="/" element={<Dashboard />} />
          </Route>

          <Route path="/login" element={<Login />} />
          <Route path="/register" element={<Register />} />

          <Route element={<ProtectedRoute />}>
            <Route element={<AppLayout />}>
              <Route path="/generate/text" element={<GenerateText />} />
              <Route path="/optimize/text" element={<OptimizeText />} />
              <Route path="/jobs/:jobId/progress" element={<JobProgress />} />
              <Route path="/jobs/:jobId/result" element={<JobResult />} />
              <Route path="/score" element={<ScoreOnly />} />
              <Route path="/templates" element={<Templates />} />
              <Route path="/feedback" element={<Feedback />} />
              <Route path="/history" element={<History />} />
              <Route path="/settings" element={<Settings />} />
            </Route>
          </Route>

          <Route path="*" element={<NotFound />} />
        </Routes>
      </Suspense>
    </ErrorBoundary>
  );
}
