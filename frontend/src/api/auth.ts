import { LanguageCode, UserRole, VerificationStatus } from '../types';
import { apiRequest } from './client';

export interface AuthUser {
  id: string;
  full_name: string;
  phone: string;
  email: string | null;
  role: UserRole;
  preferred_language: LanguageCode;
  verification_status: VerificationStatus;
  state: string;
  district: string;
  village_or_city: string | null;
}

export interface TokenResponse {
  access_token: string;
  refresh_token: string;
  token_type: 'bearer';
  user: AuthUser;
}

export type BuyerBusinessType =
  | 'wholesaler'
  | 'retailer'
  | 'processor'
  | 'exporter'
  | 'mandi_trader'
  | 'fpo_buyer';

export interface RegisterPayload {
  full_name: string;
  phone: string;
  email?: string | null;
  password: string;
  role: 'farmer' | 'buyer' | 'transporter';
  preferred_language: LanguageCode;
  state: string;
  district: string;
  village_or_city?: string | null;
  business_name?: string | null;
  business_type?: BuyerBusinessType | null;
}

export interface LoginPayload {
  identifier: string;
  password: string;
}

export function registerUser(payload: RegisterPayload): Promise<TokenResponse> {
  return apiRequest<TokenResponse>('/auth/register', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function loginUser(payload: LoginPayload): Promise<TokenResponse> {
  return apiRequest<TokenResponse>('/auth/login', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function logoutUser(refreshToken: string): Promise<{ message: string }> {
  return apiRequest<{ message: string }>('/auth/logout', {
    method: 'POST',
    body: JSON.stringify({ refresh_token: refreshToken }),
  });
}

export function logoutAllSessions(): Promise<{ message: string }> {
  return apiRequest<{ message: string }>('/auth/logout-all', {
    method: 'POST',
  });
}

export function getCurrentUser(): Promise<AuthUser> {
  return apiRequest<AuthUser>('/auth/me');
}
