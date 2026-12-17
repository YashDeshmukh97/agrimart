export type UserRole = 'farmer' | 'buyer' | 'transporter' | 'admin';

export type LanguageCode = 'en' | 'hi' | 'mr';

export type VerificationStatus = 'pending' | 'verified' | 'rejected';

export type CropQualityGrade = 'A' | 'B' | 'C' | 'organic';

export type CropUnit = 'kg' | 'quintal' | 'ton';

export type CropStatus =
  | 'draft'
  | 'active'
  | 'in_pool'
  | 'reserved'
  | 'sold'
  | 'expired'
  | 'archived';

export type GroupPoolStatus = 'open' | 'locked' | 'bidding' | 'sold' | 'cancelled';

export type BidStatus =
  | 'pending'
  | 'countered'
  | 'accepted'
  | 'rejected'
  | 'withdrawn'
  | 'expired';

export type OrderStatus =
  | 'pending_confirmation'
  | 'confirmed'
  | 'packed'
  | 'in_transit'
  | 'delivered'
  | 'completed'
  | 'cancelled'
  | 'disputed';

export interface DemoUserSummary {
  id: string;
  fullName: string;
  role: UserRole;
  phoneMasked: string;
  state: string;
  district: string;
  verificationStatus: VerificationStatus;
  isActive: boolean;
  joinedDate: string;
  isDemo: true;
}

export interface DemoCropListing {
  id: string;
  cropName: string;
  category: string;
  variety: string;
  quantity: number;
  unit: CropUnit;
  minPricePerUnit: number;
  qualityGrade: CropQualityGrade;
  harvestDate: string;
  state: string;
  district: string;
  farmerName: string;
  farmerVerified: boolean;
  status: CropStatus;
  description: string;
  isDemo: true;
}

export interface DemoGroupPool {
  id: string;
  title: string;
  cropName: string;
  variety: string;
  qualityGrade: CropQualityGrade;
  targetQuantity: number;
  currentQuantity: number;
  unit: CropUnit;
  targetPricePerUnit: number;
  memberCount: number;
  district: string;
  state: string;
  targetMandi: string;
  deadline: string;
  status: GroupPoolStatus;
  isDemo: true;
}

export interface DemoBid {
  id: string;
  targetTitle: string;
  targetType: 'listing' | 'pool';
  buyerName: string;
  sellerName: string;
  quantityRequested: number;
  unit: CropUnit;
  offeredPricePerUnit: number;
  totalAmount: number;
  status: BidStatus;
  updatedAt: string;
  note: string;
  isDemo: true;
}

export interface DemoOrder {
  id: string;
  orderNumber: string;
  cropName: string;
  buyerName: string;
  sellerName: string;
  quantity: number;
  unit: CropUnit;
  agreedPricePerUnit: number;
  totalAmount: number;
  deliveryDistrict: string;
  deliveryState: string;
  status: OrderStatus;
  createdAt: string;
  isDemo: true;
}

export interface DemoMandiPricePoint {
  date: string;
  mandiName: string;
  district: string;
  cropName: string;
  minPrice: number;
  modalPrice: number;
  maxPrice: number;
  isDemo: true;
}

export interface DemoMandiComparison {
  mandi: string;
  district: string;
  modalPrice: number;
  arrivalsTonnes: number;
  isDemo: true;
}

export interface ToastMessage {
  id: string;
  type: 'success' | 'error' | 'info' | 'warning';
  title: string;
  description?: string;
  onClick?: () => void;
}

export interface NavItem {
  labelKey: string;
  fallbackLabel: string;
  path: string;
  iconName:
    | 'LayoutDashboard'
    | 'Sprout'
    | 'PlusCircle'
    | 'Store'
    | 'Users'
    | 'ShoppingBag'
    | 'TrendingUp'
    | 'Bot'
    | 'User'
    | 'Gavel'
    | 'ShieldCheck'
    | 'BarChart3'
    | 'PackageCheck'
    | 'Truck'
    | 'UserCheck'
    | 'Building2'
    | 'CreditCard'
    | 'ScrollText'
    | 'FileSpreadsheet';
}
