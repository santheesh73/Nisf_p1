import { Navigate, Outlet, useLocation } from "react-router-dom";
import Loader from "../common/Loader";
import { useAuth } from "../../context/AuthContext";
import { buildLoginUrl } from "../../utils/returnUrl";

export default function ProtectedRoute() {
  const { isAuthenticated, loading } = useAuth();
  const location = useLocation();

  if (loading) {
    return (
      <div className="flex min-h-[60vh] items-center justify-center">
        <Loader label="Loading workspace" />
      </div>
    );
  }

  if (!isAuthenticated) {
    return <Navigate to={buildLoginUrl(location)} replace />;
  }

  return <Outlet />;
}
