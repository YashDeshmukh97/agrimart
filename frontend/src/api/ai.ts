import { LanguageCode } from '../types';
import { apiRequest } from './client';
import { CropCreatePayload, CropListing } from './crops';

export type AIResponseMode = 'gemini_ai' | 'rule_based_fallback';

export interface AIDataSourceItem {
  tool: string;
  source_table: string;
  record_count: number;
  available: boolean;
  contains_demo_data: boolean;
}

export interface ChatMessageItem {
  id: string;
  session_id: string;
  sender: 'user' | 'assistant';
  content: string;
  language: LanguageCode;
  tool_calls_used: string[];
  data_sources: AIDataSourceItem[];
  contains_demo_data: boolean;
  response_mode?: AIResponseMode;
  fallback_reason?: string | null;
  created_at: string;
}

export interface ChatSessionSummary {
  id: string;
  title: string;
  language: LanguageCode;
  message_count: number;
  last_message_preview: string | null;
  created_at: string;
  updated_at: string;
}

export interface ChatSessionListResponse {
  configured: boolean;
  model: string;
  items: ChatSessionSummary[];
}

export interface ChatSessionDetailResponse {
  configured: boolean;
  model: string;
  session: ChatSessionSummary;
  messages: ChatMessageItem[];
}

export interface AIChatResponse {
  session: ChatSessionSummary;
  user_message: ChatMessageItem;
  assistant_message: ChatMessageItem;
  pending_crop_draft: CropCreatePayload | null;
  model: string;
  response_mode?: AIResponseMode;
  fallback_reason?: string | null;
}

export interface AIConfirmCropResponse {
  session: ChatSessionSummary;
  crop: CropListing;
  assistant_message: ChatMessageItem;
}

export function listAISessions(): Promise<ChatSessionListResponse> {
  return apiRequest<ChatSessionListResponse>('/ai/sessions');
}

export function createAISession(
  language: LanguageCode,
  title?: string
): Promise<ChatSessionDetailResponse> {
  return apiRequest<ChatSessionDetailResponse>('/ai/sessions', {
    method: 'POST',
    body: JSON.stringify({ language, title }),
  });
}

export function getAISessionDetail(sessionId: string): Promise<ChatSessionDetailResponse> {
  return apiRequest<ChatSessionDetailResponse>(`/ai/sessions/${sessionId}`);
}

export function deleteAISession(sessionId: string): Promise<void> {
  return apiRequest<void>(`/ai/sessions/${sessionId}`, {
    method: 'DELETE',
  });
}

export function sendAIMessage(payload: {
  message: string;
  language: LanguageCode;
  session_id?: string | null;
}): Promise<AIChatResponse> {
  return apiRequest<AIChatResponse>('/ai/chat', {
    method: 'POST',
    body: JSON.stringify({
      message: payload.message,
      language: payload.language,
      session_id: payload.session_id ?? null,
    }),
  });
}

export function confirmCropFromAISession(
  sessionId: string,
  draft: CropCreatePayload
): Promise<AIConfirmCropResponse> {
  return apiRequest<AIConfirmCropResponse>(`/ai/sessions/${sessionId}/confirm-crop`, {
    method: 'POST',
    body: JSON.stringify(draft),
  });
}
