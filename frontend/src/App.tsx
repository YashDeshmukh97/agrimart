import React, { Suspense, lazy } from 'react';
import { BrowserRouter, Link, Route, Routes } from 'react-router-dom';
import {
  ProtectedRoute,
  PublicOnlyRoute,
  RoleGuard,
} from './components/layout/RouteGuards';
import { LoadingSpinner } from './components/ui/LoadingSpinner';
import { ToastContainer } from './components/ui/Toast';
import { AuthProvider } from './context/AuthContext';
import { LanguageProvider, useLanguage } from './context/LanguageContext';
import { ToastProvider } from './context/ToastContext';
import { ROUTES } from './routes/routeConfig';

const LandingPage = lazy(() =>
  import('./pages/LandingPage').then((m) => ({ default: m.LandingPage }))
);
const LoginPage = lazy(() =>
  import('./pages/auth/LoginPage').then((m) => ({ default: m.LoginPage }))
);
const RegisterPage = lazy(() =>
  import('./pages/auth/RegisterPage').then((m) => ({ default: m.RegisterPage }))
);
const FarmerDashboardPage = lazy(() =>
  import('./pages/farmer/FarmerDashboardPage').then((m) => ({ default: m.FarmerDashboardPage }))
);
const FarmerCropsPage = lazy(() =>
  import('./pages/farmer/FarmerCropsPage').then((m) => ({ default: m.FarmerCropsPage }))
);
const AddCropPage = lazy(() =>
  import('./pages/farmer/AddCropPage').then((m) => ({ default: m.AddCropPage }))
);
const FarmerGroupSellingPage = lazy(() =>
  import('./pages/farmer/FarmerGroupSellingPage').then((m) => ({
    default: m.FarmerGroupSellingPage,
  }))
);
const FarmerPricesPage = lazy(() =>
  import('./pages/farmer/FarmerPricesPage').then((m) => ({ default: m.FarmerPricesPage }))
);
const FarmerDemandPage = lazy(() =>
  import('./pages/farmer/FarmerDemandPage').then((m) => ({ default: m.FarmerDemandPage }))
);
const FarmerAssistantPage = lazy(() =>
  import('./pages/farmer/FarmerAssistantPage').then((m) => ({ default: m.FarmerAssistantPage }))
);
const BuyerDashboardPage = lazy(() =>
  import('./pages/buyer/BuyerDashboardPage').then((m) => ({ default: m.BuyerDashboardPage }))
);
const BuyerPoolsPage = lazy(() =>
  import('./pages/buyer/BuyerPoolsPage').then((m) => ({ default: m.BuyerPoolsPage }))
);
const BuyerBidsPage = lazy(() =>
  import('./pages/buyer/BuyerBidsPage').then((m) => ({ default: m.BuyerBidsPage }))
);
const BuyerBidDetailPage = lazy(() =>
  import('./pages/buyer/BuyerBidDetailPage').then((m) => ({ default: m.BuyerBidDetailPage }))
);
const FarmerBidsPage = lazy(() =>
  import('./pages/farmer/FarmerBidsPage').then((m) => ({ default: m.FarmerBidsPage }))
);
const FarmerBidDetailPage = lazy(() =>
  import('./pages/farmer/FarmerBidDetailPage').then((m) => ({ default: m.FarmerBidDetailPage }))
);
const MarketplacePage = lazy(() =>
  import('./pages/shared/MarketplacePage').then((m) => ({ default: m.MarketplacePage }))
);
const CropDetailPage = lazy(() =>
  import('./pages/shared/CropDetailPage').then((m) => ({ default: m.CropDetailPage }))
);
const OrdersPage = lazy(() =>
  import('./pages/shared/OrdersPage').then((m) => ({ default: m.OrdersPage }))
);
const OrderDetailPage = lazy(() =>
  import('./pages/shared/OrderDetailPage').then((m) => ({ default: m.OrderDetailPage }))
);
const ProfilePage = lazy(() =>
  import('./pages/shared/ProfilePage').then((m) => ({ default: m.ProfilePage }))
);
const DeliveriesPage = lazy(() =>
  import('./pages/shared/DeliveriesPage').then((m) => ({ default: m.DeliveriesPage }))
);
const DeliveryDetailPage = lazy(() =>
  import('./pages/shared/DeliveryDetailPage').then((m) => ({ default: m.DeliveryDetailPage }))
);
const TransporterDashboardPage = lazy(() =>
  import('./pages/transporter/TransporterDashboardPage').then((m) => ({
    default: m.TransporterDashboardPage,
  }))
);
const AdminDashboardPage = lazy(() =>
  import('./pages/admin/AdminDashboardPage').then((m) => ({ default: m.AdminDashboardPage }))
);
const AdminUsersPage = lazy(() =>
  import('./pages/admin/AdminUsersPage').then((m) => ({ default: m.AdminUsersPage }))
);
const AdminFarmersPage = lazy(() =>
  import('./pages/admin/AdminFarmersPage').then((m) => ({ default: m.AdminFarmersPage }))
);
const AdminBuyersPage = lazy(() =>
  import('./pages/admin/AdminBuyersPage').then((m) => ({ default: m.AdminBuyersPage }))
);
const AdminListingsPage = lazy(() =>
  import('./pages/admin/AdminListingsPage').then((m) => ({ default: m.AdminListingsPage }))
);
const AdminPoolsPage = lazy(() =>
  import('./pages/admin/AdminPoolsPage').then((m) => ({ default: m.AdminPoolsPage }))
);
const AdminOrdersPage = lazy(() =>
  import('./pages/admin/AdminOrdersPage').then((m) => ({ default: m.AdminOrdersPage }))
);
const AdminBidsPage = lazy(() =>
  import('./pages/admin/AdminBidsPage').then((m) => ({ default: m.AdminBidsPage }))
);
const AdminPaymentsPage = lazy(() =>
  import('./pages/admin/AdminPaymentsPage').then((m) => ({ default: m.AdminPaymentsPage }))
);
const AdminLogisticsPage = lazy(() =>
  import('./pages/admin/AdminLogisticsPage').then((m) => ({ default: m.AdminLogisticsPage }))
);
const AdminAuditLogsPage = lazy(() =>
  import('./pages/admin/AdminAuditLogsPage').then((m) => ({ default: m.AdminAuditLogsPage }))
);
const AdminReportsPage = lazy(() =>
  import('./pages/admin/AdminReportsPage').then((m) => ({ default: m.AdminReportsPage }))
);
const AdminAnalyticsPage = lazy(() =>
  import('./pages/admin/AdminAnalyticsPage').then((m) => ({ default: m.AdminAnalyticsPage }))
);

const RouteErrorFallback: React.FC<{ message: string; onRetry: () => void }> = ({
  message,
  onRetry,
}) => {
  const { t } = useLanguage();
  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-offwhite px-4 text-center">
      <h1 className="text-2xl font-extrabold text-forest-900">{t.errors.somethingWentWrong}</h1>
      <p className="mt-2 max-w-md text-xs text-slate-600">{message}</p>
      <button type="button" onClick={onRetry} className="mm-btn-primary mt-5">
        {t.errors.tryAgain}
      </button>
    </div>
  );
};

class RouteErrorBoundary extends React.Component<
  { children: React.ReactNode },
  { hasError: boolean; message: string }
> {
  constructor(props: { children: React.ReactNode }) {
    super(props);
    this.state = { hasError: false, message: '' };
  }

  static getDerivedStateFromError(error: Error) {
    return { hasError: true, message: error.message };
  }

  render() {
    if (this.state.hasError) {
      return (
        <RouteErrorFallback
          message={this.state.message}
          onRetry={() => this.setState({ hasError: false, message: '' })}
        />
      );
    }
    return this.props.children;
  }
}

const RouteFallback: React.FC = () => (
  <div className="flex min-h-screen items-center justify-center bg-offwhite">
    <LoadingSpinner size="lg" />
  </div>
);

const NotFoundPage: React.FC = () => {
  const { t } = useLanguage();
  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-offwhite px-4 text-center">
      <h1 className="text-4xl font-extrabold text-forest-900">404</h1>
      <p className="mt-2 text-sm text-slate-600">{t.errors.notFoundDesc}</p>
      <Link to={ROUTES.PUBLIC.LANDING} className="mm-btn-primary mt-6">
        {t.errors.returnHome}
      </Link>
    </div>
  );
};

export const App: React.FC = () => {
  return (
    <LanguageProvider>
      <AuthProvider>
        <ToastProvider>
          <BrowserRouter>
            <RouteErrorBoundary>
              <Suspense fallback={<RouteFallback />}>
                <Routes>
                {/* Public Routes */}
                <Route path={ROUTES.PUBLIC.LANDING} element={<LandingPage />} />

                <Route element={<PublicOnlyRoute />}>
                  <Route path={ROUTES.PUBLIC.LOGIN} element={<LoginPage />} />
                  <Route path={ROUTES.PUBLIC.REGISTER} element={<RegisterPage />} />
                </Route>

                {/* Authenticated Routes */}
                <Route element={<ProtectedRoute />}>
                  {/* Farmer Routes */}
                  <Route element={<RoleGuard allowedRoles={['farmer']} />}>
                    <Route path={ROUTES.FARMER.DASHBOARD} element={<FarmerDashboardPage />} />
                    <Route path={ROUTES.FARMER.CROPS} element={<FarmerCropsPage />} />
                    <Route path={ROUTES.FARMER.ADD_CROP} element={<AddCropPage />} />
                    <Route
                      path={ROUTES.FARMER.MARKETPLACE}
                      element={<MarketplacePage role="farmer" />}
                    />
                    <Route
                      path={ROUTES.FARMER.MARKETPLACE_DETAIL}
                      element={<CropDetailPage role="farmer" />}
                    />
                    <Route path={ROUTES.FARMER.BIDS} element={<FarmerBidsPage />} />
                    <Route path={ROUTES.FARMER.BID_DETAIL} element={<FarmerBidDetailPage />} />
                    <Route path={ROUTES.FARMER.GROUP_SELLING} element={<FarmerGroupSellingPage />} />
                    <Route path={ROUTES.FARMER.ORDERS} element={<OrdersPage role="farmer" />} />
                    <Route
                      path={ROUTES.FARMER.ORDER_DETAIL}
                      element={<OrderDetailPage role="farmer" />}
                    />
                    <Route path={ROUTES.FARMER.DELIVERIES} element={<DeliveriesPage role="farmer" />} />
                    <Route
                      path={ROUTES.FARMER.DELIVERY_DETAIL}
                      element={<DeliveryDetailPage role="farmer" />}
                    />
                    <Route path={ROUTES.FARMER.PRICES} element={<FarmerPricesPage />} />
                    <Route path={ROUTES.FARMER.DEMAND} element={<FarmerDemandPage />} />
                    <Route path={ROUTES.FARMER.ASSISTANT} element={<FarmerAssistantPage />} />
                    <Route path={ROUTES.FARMER.PROFILE} element={<ProfilePage role="farmer" />} />
                  </Route>

                  {/* Buyer Routes */}
                  <Route element={<RoleGuard allowedRoles={['buyer']} />}>
                    <Route path={ROUTES.BUYER.DASHBOARD} element={<BuyerDashboardPage />} />
                    <Route
                      path={ROUTES.BUYER.MARKETPLACE}
                      element={<MarketplacePage role="buyer" />}
                    />
                    <Route
                      path={ROUTES.BUYER.MARKETPLACE_DETAIL}
                      element={<CropDetailPage role="buyer" />}
                    />
                    <Route path={ROUTES.BUYER.GROUP_POOLS} element={<BuyerPoolsPage />} />
                    <Route path={ROUTES.BUYER.BIDS} element={<BuyerBidsPage />} />
                    <Route path={ROUTES.BUYER.BID_DETAIL} element={<BuyerBidDetailPage />} />
                    <Route path={ROUTES.BUYER.ORDERS} element={<OrdersPage role="buyer" />} />
                    <Route
                      path={ROUTES.BUYER.ORDER_DETAIL}
                      element={<OrderDetailPage role="buyer" />}
                    />
                    <Route path={ROUTES.BUYER.DELIVERIES} element={<DeliveriesPage role="buyer" />} />
                    <Route
                      path={ROUTES.BUYER.DELIVERY_DETAIL}
                      element={<DeliveryDetailPage role="buyer" />}
                    />
                    <Route path={ROUTES.BUYER.PROFILE} element={<ProfilePage role="buyer" />} />
                  </Route>

                  {/* Transporter Routes */}
                  <Route element={<RoleGuard allowedRoles={['transporter']} />}>
                    <Route path={ROUTES.TRANSPORTER.DASHBOARD} element={<TransporterDashboardPage />} />
                    <Route
                      path={ROUTES.TRANSPORTER.DELIVERIES}
                      element={<DeliveriesPage role="transporter" />}
                    />
                    <Route
                      path={ROUTES.TRANSPORTER.DELIVERY_DETAIL}
                      element={<DeliveryDetailPage role="transporter" />}
                    />
                    <Route path={ROUTES.TRANSPORTER.PROFILE} element={<ProfilePage role="transporter" />} />
                  </Route>

                  {/* Admin Routes */}
                  <Route element={<RoleGuard allowedRoles={['admin']} />}>
                    <Route path={ROUTES.ADMIN.DASHBOARD} element={<AdminDashboardPage />} />
                    <Route path={ROUTES.ADMIN.USERS} element={<AdminUsersPage />} />
                    <Route path={ROUTES.ADMIN.FARMERS} element={<AdminFarmersPage />} />
                    <Route path={ROUTES.ADMIN.BUYERS} element={<AdminBuyersPage />} />
                    <Route path={ROUTES.ADMIN.CROPS} element={<AdminListingsPage />} />
                    <Route path={ROUTES.ADMIN.LISTINGS} element={<AdminListingsPage />} />
                    <Route path={ROUTES.ADMIN.POOLS} element={<AdminPoolsPage />} />
                    <Route path={ROUTES.ADMIN.ORDERS} element={<AdminOrdersPage />} />
                    <Route path={ROUTES.ADMIN.BIDS} element={<AdminBidsPage />} />
                    <Route path={ROUTES.ADMIN.PAYMENTS} element={<AdminPaymentsPage />} />
                    <Route path={ROUTES.ADMIN.LOGISTICS} element={<AdminLogisticsPage />} />
                    <Route path={ROUTES.ADMIN.TRANSPORTERS} element={<AdminLogisticsPage />} />
                    <Route
                      path={ROUTES.ADMIN.DELIVERY_DETAIL}
                      element={<DeliveryDetailPage role="admin" />}
                    />
                    <Route path={ROUTES.ADMIN.AUDIT_LOGS} element={<AdminAuditLogsPage />} />
                    <Route path={ROUTES.ADMIN.REPORTS} element={<AdminReportsPage />} />
                    <Route path={ROUTES.ADMIN.ANALYTICS} element={<AdminAnalyticsPage />} />
                    <Route path={ROUTES.ADMIN.PROFILE} element={<ProfilePage role="admin" />} />
                  </Route>
                </Route>

                {/* Fallback */}
                <Route path="*" element={<NotFoundPage />} />
              </Routes>
              </Suspense>
            </RouteErrorBoundary>
          </BrowserRouter>
          <ToastContainer />
        </ToastProvider>
      </AuthProvider>
    </LanguageProvider>
  );
};

export default App;
