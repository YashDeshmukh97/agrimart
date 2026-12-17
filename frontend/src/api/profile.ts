import { LanguageCode, UserRole, VerificationStatus } from '../types';
import { BuyerBusinessType } from './auth';
import { apiRequest } from './client';

export interface FarmerProfileData {
  farm_size_acres: string | number | null;
  primary_crops: string[];
  fpo_name: string | null;
  upi_id: string | null;
  bank_account_last4: string | null;
  kyc_doc_ref: string | null;
}

export interface BuyerProfileData {
  business_name: string;
  business_type: BuyerBusinessType;
  gst_number: string | null;
  mandi_license_no: string | null;
  preferred_categories: string[];
}

export interface TransporterProfileData {
  display_name: string;
  phone_number: string;
  transport_business_name: string;
  vehicle_type: 'mini_truck' | 'pickup_van' | 'tractor_trolley' | 'heavy_truck' | 'tempo' | 'other';
  vehicle_registration_ref: string;
  service_regions: string[];
  availability_status: 'available' | 'busy' | 'offline';
  account_status: 'pending_verification' | 'active' | 'inactive' | 'suspended';
  verified_at: string | null;
}

export interface ProfileResponse {
  id: string;
  full_name: string;
  phone: string;
  email: string | null;
  role: UserRole;
  preferred_language: LanguageCode;
  state: string;
  district: string;
  village_or_city: string | null;
  address: string | null;
  latitude: string | number | null;
  longitude: string | number | null;
  verification_status: VerificationStatus;
  farmer_profile: FarmerProfileData | null;
  buyer_profile: BuyerProfileData | null;
  transporter_profile?: TransporterProfileData | null;
}

export interface ProfileUpdatePayload {
  full_name: string;
  email?: string | null;
  preferred_language: LanguageCode;
  state: string;
  district: string;
  village_or_city?: string | null;
  address?: string | null;
  latitude?: number | null;
  longitude?: number | null;
}

export interface PasswordChangePayload {
  current_password: string;
  new_password: string;
}

export function getProfile(): Promise<ProfileResponse> {
  return apiRequest<ProfileResponse>('/profile');
}

export function updateBaseProfile(payload: ProfileUpdatePayload): Promise<ProfileResponse> {
  return apiRequest<ProfileResponse>('/profile', {
    method: 'PUT',
    body: JSON.stringify(payload),
  });
}

export function updateFarmerProfile(payload: FarmerProfileData): Promise<FarmerProfileData> {
  return apiRequest<FarmerProfileData>('/profile/farmer', {
    method: 'PUT',
    body: JSON.stringify(payload),
  });
}

export function updateBuyerProfile(payload: BuyerProfileData): Promise<BuyerProfileData> {
  return apiRequest<BuyerProfileData>('/profile/buyer', {
    method: 'PUT',
    body: JSON.stringify(payload),
  });
}

export function changePassword(payload: PasswordChangePayload): Promise<{ message: string }> {
  return apiRequest<{ message: string }>('/profile/password', {
    method: 'PUT',
    body: JSON.stringify(payload),
  });
}
