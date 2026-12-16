import { NavItem, UserRole } from '../types';

export const ROUTES = {
  PUBLIC: {
    LANDING: '/',
    LOGIN: '/login',
    REGISTER: '/register',
  },
  FARMER: {
    DASHBOARD: '/farmer/dashboard',
    CROPS: '/farmer/crops',
    ADD_CROP: '/farmer/crops/add',
    MARKETPLACE: '/farmer/marketplace',
    MARKETPLACE_DETAIL: '/farmer/marketplace/:cropId',
    BIDS: '/farmer/bids',
    BID_DETAIL: '/farmer/bids/:bidId',
    GROUP_SELLING: '/farmer/group-selling',
    ORDERS: '/farmer/orders',
    ORDER_DETAIL: '/farmer/orders/:orderId',
    DELIVERIES: '/farmer/deliveries',
    DELIVERY_DETAIL: '/farmer/deliveries/:deliveryId',
    DEMAND: '/farmer/demand',
    PRICES: '/farmer/prices',
    ASSISTANT: '/farmer/assistant',
    PROFILE: '/farmer/profile',
  },
  BUYER: {
    DASHBOARD: '/buyer/dashboard',
    MARKETPLACE: '/buyer/marketplace',
    MARKETPLACE_DETAIL: '/buyer/marketplace/:cropId',
    GROUP_POOLS: '/buyer/group-pools',
    BIDS: '/buyer/bids',
    BID_DETAIL: '/buyer/bids/:bidId',
    ORDERS: '/buyer/orders',
    ORDER_DETAIL: '/buyer/orders/:orderId',
    DELIVERIES: '/buyer/deliveries',
    DELIVERY_DETAIL: '/buyer/deliveries/:deliveryId',
    PROFILE: '/buyer/profile',
  },
  TRANSPORTER: {
    DASHBOARD: '/transporter/dashboard',
    DELIVERIES: '/transporter/deliveries',
    DELIVERY_DETAIL: '/transporter/deliveries/:deliveryId',
    PROFILE: '/transporter/profile',
  },
  ADMIN: {
    DASHBOARD: '/admin/dashboard',
    USERS: '/admin/users',
    FARMERS: '/admin/farmers',
    BUYERS: '/admin/buyers',
    CROPS: '/admin/crops',
    LISTINGS: '/admin/listings',
    POOLS: '/admin/pools',
    ORDERS: '/admin/orders',
    BIDS: '/admin/bids',
    PAYMENTS: '/admin/payments',
    LOGISTICS: '/admin/logistics',
    TRANSPORTERS: '/admin/transporters',
    DELIVERY_DETAIL: '/admin/deliveries/:deliveryId',
    AUDIT_LOGS: '/admin/audit-logs',
    REPORTS: '/admin/reports',
    ANALYTICS: '/admin/analytics',
    PROFILE: '/admin/profile',
  },
} as const;

export function getRoleDashboardPath(role: UserRole): string {
  switch (role) {
    case 'farmer':
      return ROUTES.FARMER.DASHBOARD;
    case 'buyer':
      return ROUTES.BUYER.DASHBOARD;
    case 'transporter':
      return ROUTES.TRANSPORTER.DASHBOARD;
    case 'admin':
      return ROUTES.ADMIN.DASHBOARD;
  }
}

export function getRoleProfilePath(role: UserRole): string {
  switch (role) {
    case 'farmer':
      return ROUTES.FARMER.PROFILE;
    case 'buyer':
      return ROUTES.BUYER.PROFILE;
    case 'transporter':
      return ROUTES.TRANSPORTER.PROFILE;
    case 'admin':
      return ROUTES.ADMIN.PROFILE;
  }
}

export function getMarketplacePath(role: 'farmer' | 'buyer'): string {
  return role === 'buyer' ? ROUTES.BUYER.MARKETPLACE : ROUTES.FARMER.MARKETPLACE;
}

export function getMarketplaceDetailPath(role: 'farmer' | 'buyer', cropId: string): string {
  const base = getMarketplacePath(role);
  return `${base}/${cropId}`;
}

export function getBuyerBidDetailPath(bidId: string): string {
  return `/buyer/bids/${bidId}`;
}

export function getFarmerBidDetailPath(bidId: string): string {
  return `/farmer/bids/${bidId}`;
}

export function getBuyerOrderDetailPath(orderId: string): string {
  return `/buyer/orders/${orderId}`;
}

export function getFarmerOrderDetailPath(orderId: string): string {
  return `/farmer/orders/${orderId}`;
}

export function getBuyerDeliveryDetailPath(deliveryId: string): string {
  return `/buyer/deliveries/${deliveryId}`;
}

export function getFarmerDeliveryDetailPath(deliveryId: string): string {
  return `/farmer/deliveries/${deliveryId}`;
}

export function getTransporterDeliveryDetailPath(deliveryId: string): string {
  return `/transporter/deliveries/${deliveryId}`;
}

export function getAdminDeliveryDetailPath(deliveryId: string): string {
  return `/admin/deliveries/${deliveryId}`;
}

export const ROLE_NAV_ITEMS: Record<UserRole, NavItem[]> = {
  farmer: [
    { labelKey: 'dashboard', fallbackLabel: 'Dashboard', path: ROUTES.FARMER.DASHBOARD, iconName: 'LayoutDashboard' },
    { labelKey: 'myCrops', fallbackLabel: 'My Crops', path: ROUTES.FARMER.CROPS, iconName: 'Sprout' },
    { labelKey: 'addCrop', fallbackLabel: 'Add Crop', path: ROUTES.FARMER.ADD_CROP, iconName: 'PlusCircle' },
    { labelKey: 'marketplace', fallbackLabel: 'Marketplace', path: ROUTES.FARMER.MARKETPLACE, iconName: 'Store' },
    { labelKey: 'incomingBids', fallbackLabel: 'Incoming Bids', path: ROUTES.FARMER.BIDS, iconName: 'Gavel' },
    { labelKey: 'groupSelling', fallbackLabel: 'Group Selling', path: ROUTES.FARMER.GROUP_SELLING, iconName: 'Users' },
    { labelKey: 'orders', fallbackLabel: 'Orders', path: ROUTES.FARMER.ORDERS, iconName: 'ShoppingBag' },
    { labelKey: 'deliveries', fallbackLabel: 'Logistics', path: ROUTES.FARMER.DELIVERIES, iconName: 'Truck' },
    { labelKey: 'mandiPrices', fallbackLabel: 'Mandi Prices', path: ROUTES.FARMER.PRICES, iconName: 'TrendingUp' },
    { labelKey: 'buyerDemand', fallbackLabel: 'Buyer Demand', path: ROUTES.FARMER.DEMAND, iconName: 'BarChart3' },
    { labelKey: 'kisanSahayak', fallbackLabel: 'Kisan Sahayak AI', path: ROUTES.FARMER.ASSISTANT, iconName: 'Bot' },
    { labelKey: 'profile', fallbackLabel: 'Profile', path: ROUTES.FARMER.PROFILE, iconName: 'User' },
  ],
  buyer: [
    { labelKey: 'dashboard', fallbackLabel: 'Dashboard', path: ROUTES.BUYER.DASHBOARD, iconName: 'LayoutDashboard' },
    { labelKey: 'marketplace', fallbackLabel: 'Marketplace', path: ROUTES.BUYER.MARKETPLACE, iconName: 'Store' },
    { labelKey: 'buyerGroupPools', fallbackLabel: 'Group Pools', path: ROUTES.BUYER.GROUP_POOLS, iconName: 'Users' },
    { labelKey: 'bids', fallbackLabel: 'My Bids', path: ROUTES.BUYER.BIDS, iconName: 'Gavel' },
    { labelKey: 'orders', fallbackLabel: 'Orders', path: ROUTES.BUYER.ORDERS, iconName: 'ShoppingBag' },
    { labelKey: 'deliveries', fallbackLabel: 'Deliveries', path: ROUTES.BUYER.DELIVERIES, iconName: 'Truck' },
    { labelKey: 'profile', fallbackLabel: 'Profile', path: ROUTES.BUYER.PROFILE, iconName: 'User' },
  ],
  transporter: [
    { labelKey: 'dashboard', fallbackLabel: 'Dashboard', path: ROUTES.TRANSPORTER.DASHBOARD, iconName: 'LayoutDashboard' },
    { labelKey: 'deliveries', fallbackLabel: 'Deliveries', path: ROUTES.TRANSPORTER.DELIVERIES, iconName: 'Truck' },
    { labelKey: 'profile', fallbackLabel: 'Profile', path: ROUTES.TRANSPORTER.PROFILE, iconName: 'User' },
  ],
  admin: [
    { labelKey: 'dashboard', fallbackLabel: 'Overview', path: ROUTES.ADMIN.DASHBOARD, iconName: 'LayoutDashboard' },
    { labelKey: 'users', fallbackLabel: 'Users', path: ROUTES.ADMIN.USERS, iconName: 'ShieldCheck' },
    { labelKey: 'adminFarmers', fallbackLabel: 'Farmers', path: ROUTES.ADMIN.FARMERS, iconName: 'UserCheck' },
    { labelKey: 'adminBuyers', fallbackLabel: 'Buyers', path: ROUTES.ADMIN.BUYERS, iconName: 'Building2' },
    { labelKey: 'adminCrops', fallbackLabel: 'Crops', path: ROUTES.ADMIN.CROPS, iconName: 'Sprout' },
    { labelKey: 'adminPools', fallbackLabel: 'Group Pools', path: ROUTES.ADMIN.POOLS, iconName: 'Users' },
    { labelKey: 'orders', fallbackLabel: 'Orders', path: ROUTES.ADMIN.ORDERS, iconName: 'PackageCheck' },
    { labelKey: 'adminBids', fallbackLabel: 'Bids', path: ROUTES.ADMIN.BIDS, iconName: 'Gavel' },
    { labelKey: 'adminPayments', fallbackLabel: 'Payments', path: ROUTES.ADMIN.PAYMENTS, iconName: 'CreditCard' },
    { labelKey: 'logistics', fallbackLabel: 'Logistics', path: ROUTES.ADMIN.LOGISTICS, iconName: 'Truck' },
    { labelKey: 'adminAuditLogs', fallbackLabel: 'Audit Logs', path: ROUTES.ADMIN.AUDIT_LOGS, iconName: 'ScrollText' },
    { labelKey: 'adminReports', fallbackLabel: 'Reports', path: ROUTES.ADMIN.REPORTS, iconName: 'FileSpreadsheet' },
    { labelKey: 'analytics', fallbackLabel: 'Analytics', path: ROUTES.ADMIN.ANALYTICS, iconName: 'BarChart3' },
    { labelKey: 'profile', fallbackLabel: 'Profile', path: ROUTES.ADMIN.PROFILE, iconName: 'User' },
  ],
};
