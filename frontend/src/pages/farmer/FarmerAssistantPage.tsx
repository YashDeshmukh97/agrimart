import React, { useCallback, useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  AlertCircle,
  Bot,
  CheckCircle2,
  Database,
  Loader2,
  MessageSquarePlus,
  RefreshCw,
  Send,
  ShieldCheck,
  Sprout,
  Trash2,
  X,
} from 'lucide-react';
import {
  ChatMessageItem,
  ChatSessionSummary,
  confirmCropFromAISession,
  createAISession,
  deleteAISession,
  getAISessionDetail,
  listAISessions,
  sendAIMessage,
} from '../../api/ai';
import { ApiError } from '../../api/client';
import { CropCreatePayload, CropListing } from '../../api/crops';
import { DashboardLayout } from '../../components/layout/DashboardLayout';
import { DemoDataBadge } from '../../components/ui/DemoDataBadge';
import { LoadingSpinner } from '../../components/ui/LoadingSpinner';
import { PageHeader } from '../../components/ui/PageHeader';
import { useLanguage } from '../../context/LanguageContext';
import { useToast } from '../../context/ToastContext';
import { ROUTES } from '../../routes/routeConfig';
import { LanguageCode } from '../../types';
import { formatINR } from '../../utils/formatters';

const SUGGESTED_PROMPTS: Record<LanguageCode, string[]> = {
  en: [
    'Summarize my active crop listings and open incoming bids.',
    'Check stored mandi prices for Onion in Maharashtra.',
    'Are there active buyers looking for Grains or Vegetables?',
    'Help me list my crop for sale on Agrimart.',
  ],
  hi: [
    'मेरी सक्रिय फसल सूचियों और आने वाली बोलियों का सारांश बताएं।',
    'महाराष्ट्र में प्याज के संग्रहीत मंडी भाव जांचें।',
    'भाई मुझे अपनी फसल बेचने के लिए सूचीबद्ध करनी है।',
    'क्या सब्जियों या अनाज के लिए सक्रिय खरीदार उपलब्ध हैं?',
  ],
  mr: [
    'माझ्या सक्रिय पीक नोंदी आणि आलेल्या बोल्यांचा सारांश द्या.',
    'महाराष्ट्रातील कांद्याचे साठवलेले बाजार भाव तपासा.',
    'मला माझे पीक Agrimart वर विक्रीसाठी नोंदवायचे आहे.',
    'भाजीपाला किंवा धान्यासाठी सक्रिय खरेदीदार आहेत का?',
  ],
};

const UI_COPY: Record<
  LanguageCode,
  {
    subtitle: string;
    newChat: string;
    sessionsTitle: string;
    emptySessions: string;
    emptyChatTitle: string;
    emptyChatDesc: string;
    inputPlaceholder: string;
    sendLabel: string;
    thinking: string;
    notConfiguredTitle: string;
    notConfiguredDesc: string;
    retry: string;
    sourcesLabel: string;
    suggestedTitle: string;
    toolsTitle: string;
    toolItems: string[];
    draftCardTitle: string;
    draftCardSubtitle: string;
    confirmCropBtn: string;
    cancelDraftBtn: string;
    createdBanner: string;
    viewMyCrops: string;
    ruleBasedBadge: string;
    geminiAiBadge: string;
  }
> = {
  en: {
    subtitle:
      'Multilingual Agrimart advisor grounded in your farm inventory, buyer interest, and verified mandi records.',
    newChat: 'New Chat',
    sessionsTitle: 'Saved Sessions',
    emptySessions: 'No previous chat sessions yet.',
    emptyChatTitle: 'Ask Kisan Sahayak',
    emptyChatDesc:
      'Ask about your crops, active buyers, stored mandi rates, group pools, or start a guided crop listing.',
    inputPlaceholder: 'Ask about your crops, buyers, mandi rates, or say "list my crop"...',
    sendLabel: 'Send',
    thinking: 'Checking Agrimart records & drafting helpful reply...',
    notConfiguredTitle: 'Kisan Sahayak Assistant Unavailable',
    notConfiguredDesc:
      'The smart advisory service is currently unavailable pending administrator setup. Your crop listings, market demand, and mandi prices remain fully accessible.',
    retry: 'Retry',
    sourcesLabel: 'Sources',
    suggestedTitle: 'Suggested Prompts',
    toolsTitle: 'Live Data Sources Checked',
    toolItems: [
      'Your Listed Crops & Stock',
      'Active Marketplace Listings',
      'Verified Mandi Price Records',
      'Buyer Demand & Enquiries',
      'Collective Group Selling Pools',
      'Your Farmer Account Summary',
    ],
    draftCardTitle: 'Confirm Crop Listing Details',
    draftCardSubtitle: 'Validated against marketplace requirements. Nothing is published until you confirm below.',
    confirmCropBtn: 'Confirm & Publish Crop',
    cancelDraftBtn: 'Discard Draft',
    createdBanner: 'Crop listing saved:',
    viewMyCrops: 'Open My Crops',
    ruleBasedBadge: 'Rule-Based Summary (Non-AI)',
    geminiAiBadge: 'Gemini AI',
  },
  hi: {
    subtitle:
      'हिंदी, मराठी और अंग्रेज़ी में आपकी फसल सूची, खरीदार मांग और मंडी भाव पर आधारित किसान सहायक।',
    newChat: 'नई चैट',
    sessionsTitle: 'सहेजी गई चैट',
    emptySessions: 'अभी तक कोई पिछली चैट नहीं है।',
    emptyChatTitle: 'किसान सहायक से पूछें',
    emptyChatDesc:
      'अपनी फसलों, सक्रिय खरीदारों, मंडी डेटा या नई फसल सूचीबद्ध करने के लिए प्रश्न पूछें।',
    inputPlaceholder: 'अपनी फसल, खरीदार, मंडी भाव या "फसल सूचीबद्ध करें" पूछें...',
    sendLabel: 'भेजें',
    thinking: 'Agrimart जानकारी जांच कर उत्तर तैयार किया जा रहा है...',
    notConfiguredTitle: 'किसान सहायक सेवा अभी उपलब्ध नहीं है',
    notConfiguredDesc:
      'स्मार्ट सहायक सेवा सेटअप लंबित होने के कारण अभी उपलब्ध नहीं है। आपकी फसलें, खरीदार मांग और मंडी भाव हमेशा की तरह उपलब्ध हैं।',
    retry: 'पुनः प्रयास करें',
    sourcesLabel: 'डेटा स्रोत',
    suggestedTitle: 'सुझाए गए प्रश्न',
    toolsTitle: 'उपलब्ध बाज़ार स्रोत',
    toolItems: [
      'आपकी फसल सूची और उपलब्ध स्टॉक',
      'सक्रिय बाज़ार फसल सूचियां',
      'सत्यापित मंडी भाव रिकॉर्ड',
      'खरीदार मांग और पूछताछ',
      'सामूहिक बिक्री (ग्रुप सेलिंग) पूल',
      'आपका किसान खाता सारांश',
    ],
    draftCardTitle: 'फसल सूची की पुष्टि करें',
    draftCardSubtitle: 'पुष्टि करने से पहले यह प्रकाशित नहीं किया जाएगा।',
    confirmCropBtn: 'पुष्टि करें और फसल जोड़ें',
    cancelDraftBtn: 'रद्द करें',
    createdBanner: 'फसल सफलतापूर्वक सहेजी गई:',
    viewMyCrops: 'मेरी फसलें देखें',
    ruleBasedBadge: 'नियम-आधारित सारांश (AI द्वारा जनरेट नहीं किया गया)',
    geminiAiBadge: 'Gemini AI',
  },
  mr: {
    subtitle:
      'मराठी, हिंदी आणि इंग्रजीमध्ये तुमची पिके, खरेदीदार मागणी आणि मंडी दरांवर आधारित किसान सहायक.',
    newChat: 'नवीन चॅट',
    sessionsTitle: 'जतन केलेली सत्रे',
    emptySessions: 'अद्याप मागील चॅट सत्रे नाहीत.',
    emptyChatTitle: 'किसान सहायकला विचारा',
    emptyChatDesc:
      'तुमची पिके, सक्रिय खरेदीदार, बाजार माहिती किंवा नवीन पीक नोंदणीबद्दल विचारा.',
    inputPlaceholder: 'पिके, खरेदीदार, बाजार भाव किंवा नवीन पीक नोंदणी विचारा...',
    sendLabel: 'पाठवा',
    thinking: 'Agrimart नोंदी तपासून अचूक उत्तर तयार होत आहे...',
    notConfiguredTitle: 'किसान सहायक सेवा सध्या उपलब्ध नाही',
    notConfiguredDesc:
      'स्मार्ट सल्लागार सेवा सेटअप प्रलंबित असल्यामुळे सध्या उपलब्ध नाही. तुमची पिके, बाजार मागणी आणि मंडी भाव नेहमीप्रमाणे उपलब्ध आहेत.',
    retry: 'पुन्हा प्रयत्न करा',
    sourcesLabel: 'माहिती स्रोत',
    suggestedTitle: 'सुचवलेले प्रश्न',
    toolsTitle: 'तपासलेले बाजार स्रोत',
    toolItems: [
      'तुमची पीक यादी आणि उपलब्ध साठा',
      'सक्रिय बाजार पीक नोंदी',
      'पडताळलेले मंडी दर नोंदी',
      'खरेदीदार मागणी आणि चौकशी',
      'गट विक्री (सामूहिक विक्री) पूल',
      'तुमच्या शेतकरी खात्याचा सारांश',
    ],
    draftCardTitle: 'पीक नोंदणी तपशील तपासा',
    draftCardSubtitle: 'तुम्ही पुष्टी करेपर्यंत नोंद प्रकाशित केली जाणार नाही.',
    confirmCropBtn: 'पुष्टी करा आणि पीक जोडा',
    cancelDraftBtn: 'मसुदा रद्द करा',
    createdBanner: 'पीक यशस्वीरित्या जतन झाले:',
    viewMyCrops: 'माझी पिके पहा',
    ruleBasedBadge: 'नियम-आधारित सारांश (AI द्वारे तयार केलेले नाही)',
    geminiAiBadge: 'Gemini AI',
  },
};

export const FarmerAssistantPage: React.FC = () => {
  const { language, setLanguage } = useLanguage();
  const { showToast } = useToast();
  const copy = UI_COPY[language];

  const [sessions, setSessions] = useState<ChatSessionSummary[]>([]);
  const [activeSessionId, setActiveSessionId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessageItem[]>([]);
  const [configured, setConfigured] = useState<boolean>(true);
  const [_modelName, setModelName] = useState<string>('');

  const [loadingSessions, setLoadingSessions] = useState<boolean>(true);
  const [loadingMessages, setLoadingMessages] = useState<boolean>(false);
  const [sending, setSending] = useState<boolean>(false);
  const [confirmingCrop, setConfirmingCrop] = useState<boolean>(false);

  const [input, setInput] = useState<string>('');
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [errorCode, setErrorCode] = useState<string | null>(null);
  const [lastFailedPrompt, setLastFailedPrompt] = useState<string | null>(null);
  const [pendingCropDraft, setPendingCropDraft] = useState<CropCreatePayload | null>(null);
  const [createdCrop, setCreatedCrop] = useState<CropListing | null>(null);

  const chatEndRef = useRef<HTMLDivElement | null>(null);

  const loadSessionMessages = useCallback(async (sessionId: string) => {
    setLoadingMessages(true);
    setErrorMsg(null);
    setErrorCode(null);
    try {
      const detail = await getAISessionDetail(sessionId);
      setConfigured(detail.configured);
      setModelName(detail.model);
      setActiveSessionId(detail.session.id);
      setMessages(detail.messages);
      setPendingCropDraft(null);
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : 'Unable to load chat session.');
      setErrorCode(err instanceof ApiError ? err.code : 'LOAD_ERROR');
    } finally {
      setLoadingMessages(false);
    }
  }, []);

  const refreshSessions = useCallback(
    async (selectFirstIfNone = false) => {
      setLoadingSessions(true);
      try {
        const res = await listAISessions();
        setConfigured(res.configured);
        setModelName(res.model);
        setSessions(res.items);
        if (selectFirstIfNone && res.items.length > 0 && !activeSessionId) {
          await loadSessionMessages(res.items[0].id);
        }
      } catch (err) {
        setErrorMsg(err instanceof ApiError ? err.message : 'Unable to load AI chat sessions.');
        setErrorCode(err instanceof ApiError ? err.code : 'SESSIONS_ERROR');
      } finally {
        setLoadingSessions(false);
      }
    },
    [activeSessionId, loadSessionMessages]
  );

  useEffect(() => {
    void refreshSessions(true);
  }, [refreshSessions]);

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages.length, sending, pendingCropDraft]);

  const handleNewChat = async () => {
    setErrorMsg(null);
    setErrorCode(null);
    setLastFailedPrompt(null);
    setPendingCropDraft(null);
    setCreatedCrop(null);
    try {
      const created = await createAISession(language);
      setConfigured(created.configured);
      setModelName(created.model);
      setActiveSessionId(created.session.id);
      setMessages([]);
      setSessions((prev) => [created.session, ...prev.filter((s) => s.id !== created.session.id)]);
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : 'Unable to create chat session.');
      setErrorCode(err instanceof ApiError ? err.code : 'SESSION_CREATE_ERROR');
    }
  };

  const handleDeleteSession = async (sessionId: string) => {
    try {
      await deleteAISession(sessionId);
      setSessions((prev) => prev.filter((s) => s.id !== sessionId));
      if (activeSessionId === sessionId) {
        setActiveSessionId(null);
        setMessages([]);
        setPendingCropDraft(null);
        setCreatedCrop(null);
      }
      showToast({ type: 'success', title: 'Chat session deleted' });
    } catch (err) {
      showToast({
        type: 'error',
        title: 'Unable to delete session',
        description: err instanceof ApiError ? err.message : 'Please try again.',
      });
    }
  };

  const handleSend = async (promptOverride?: string) => {
    const query = (promptOverride ?? input).trim();
    if (!query || sending) return;

    setSending(true);
    setErrorMsg(null);
    setErrorCode(null);
    setLastFailedPrompt(null);
    setCreatedCrop(null);

    try {
      const response = await sendAIMessage({
        message: query,
        language,
        session_id: activeSessionId,
      });

      setActiveSessionId(response.session.id);
      setMessages((prev) => [...prev, response.user_message, response.assistant_message]);
      setPendingCropDraft(response.pending_crop_draft ?? null);
      setSessions((prev) => [
        response.session,
        ...prev.filter((s) => s.id !== response.session.id),
      ]);
      if (!promptOverride) {
        setInput('');
      }
    } catch (err) {
      const apiErr = err instanceof ApiError ? err : null;
      if (apiErr?.code === 'AI_NOT_CONFIGURED' || apiErr?.status === 503) {
        setConfigured(false);
      }
      setErrorMsg(apiErr ? apiErr.message : 'Unable to reach Kisan Sahayak AI.');
      setErrorCode(apiErr ? apiErr.code : 'NETWORK_ERROR');
      setLastFailedPrompt(query);
    } finally {
      setSending(false);
    }
  };

  const handleConfirmCrop = async () => {
    if (!pendingCropDraft || !activeSessionId || confirmingCrop) return;
    setConfirmingCrop(true);
    setErrorMsg(null);
    try {
      const res = await confirmCropFromAISession(activeSessionId, pendingCropDraft);
      setCreatedCrop(res.crop);
      setPendingCropDraft(null);
      setMessages((prev) => [...prev, res.assistant_message]);
      setSessions((prev) => [res.session, ...prev.filter((s) => s.id !== res.session.id)]);
      showToast({
        type: 'success',
        title: `${res.crop.crop_name} listed cleanly`,
        description: 'Your crop listing is now published in Agrimart.',
      });
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : 'Unable to save crop listing.';
      setErrorMsg(msg);
      showToast({ type: 'error', title: 'Crop listing failed', description: msg });
    } finally {
      setConfirmingCrop(false);
    }
  };

  return (
    <DashboardLayout role="farmer">
      <PageHeader
        title="Kisan Sahayak AI"
        subtitle={copy.subtitle}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            {(['en', 'hi', 'mr'] as const).map((lang) => (
              <button
                key={lang}
                type="button"
                onClick={() => setLanguage(lang)}
                className={`min-h-[38px] rounded-xl px-3 py-1.5 text-xs font-bold transition ${
                  language === lang
                    ? 'bg-forest text-white shadow-sm'
                    : 'border border-forest-200 bg-white text-forest-900 hover:bg-forest-50'
                }`}
              >
                {lang === 'en' ? 'English' : lang === 'hi' ? 'हिन्दी' : 'मराठी'}
              </button>
            ))}
            <button
              type="button"
              onClick={() => void handleNewChat()}
              className="mm-btn-secondary min-h-[38px] px-3 py-1.5 text-xs"
            >
              <MessageSquarePlus className="h-4 w-4" />
              <span>{copy.newChat}</span>
            </button>
          </div>
        }
      />

      {!configured && (
        <div
          role="alert"
          className="mb-5 flex items-start gap-3 rounded-2xl border border-gold-400 bg-gold-50 p-4 text-xs text-gold-900"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-gold-700" />
          <div>
            <p className="font-bold">{copy.notConfiguredTitle}</p>
            <p className="mt-1 text-gold-800">{copy.notConfiguredDesc}</p>
          </div>
        </div>
      )}

      {errorMsg && configured && (
        <div
          role="alert"
          className="mb-5 flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-red-200 bg-red-50 p-4 text-xs text-red-800"
        >
          <div className="flex items-start gap-2.5">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-red-600" />
            <div>
              <p className="font-bold">{errorCode || 'AI_ERROR'}</p>
              <p className="mt-0.5">{errorMsg}</p>
            </div>
          </div>
          {lastFailedPrompt && (
            <button
              type="button"
              onClick={() => void handleSend(lastFailedPrompt)}
              disabled={sending}
              className="inline-flex min-h-[36px] items-center gap-1.5 rounded-xl border border-red-300 bg-white px-3 py-1.5 font-bold text-red-800 hover:bg-red-100"
            >
              <RefreshCw className="h-3.5 w-3.5" />
              <span>{copy.retry}</span>
            </button>
          )}
        </div>
      )}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        {/* Main Conversation Panel */}
        <div className="mm-card flex h-[580px] flex-col justify-between overflow-hidden lg:col-span-8">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-forest-100 bg-forest px-5 py-3.5 text-white">
            <div className="flex items-center gap-2.5">
              <Bot className="h-5 w-5 text-gold" />
              <div>
                <p className="text-sm font-bold">Kisan Sahayak</p>
                <p className="text-[11px] text-forest-200">
                  हिन्दी • मराठी • English
                </p>
              </div>
            </div>
            <span className="inline-flex items-center gap-1.5 rounded-full border border-white/20 bg-white/10 px-2.5 py-0.5 text-[11px] font-semibold text-forest-50">
              <ShieldCheck className="h-3.5 w-3.5 text-gold" />
              <span>Verified Market Records</span>
            </span>
          </div>

          <div className="flex-1 space-y-3 overflow-y-auto bg-offwhite p-4">
            {loadingMessages ? (
              <div className="flex h-full items-center justify-center">
                <LoadingSpinner size="md" />
              </div>
            ) : messages.length === 0 ? (
              <div className="flex h-full flex-col items-center justify-center px-4 text-center">
                <div className="mb-3 rounded-2xl bg-forest-50 p-3 text-forest">
                  <Sprout className="h-7 w-7" />
                </div>
                <p className="text-sm font-extrabold text-forest-900">{copy.emptyChatTitle}</p>
                <p className="mt-1 max-w-md text-xs text-slate-600">{copy.emptyChatDesc}</p>
              </div>
            ) : (
              messages.map((msg) => (
                <div
                  key={msg.id}
                  className={`flex ${msg.sender === 'user' ? 'justify-end' : 'justify-start'}`}
                >
                  <div
                    className={`max-w-[88%] rounded-2xl px-4 py-3 text-sm leading-relaxed shadow-sm ${
                      msg.sender === 'user'
                        ? 'bg-forest text-white'
                        : 'border border-forest-100 bg-white text-slate-800'
                    }`}
                  >
                    <p className="whitespace-pre-wrap break-words">{msg.content}</p>

                    {msg.sender === 'assistant' && (
                      <div className="mt-2.5 flex flex-wrap items-center gap-1.5 border-t border-slate-100 pt-2">
                        {msg.response_mode === 'rule_based_fallback' ? (
                          <span className="inline-flex items-center gap-1 rounded-full border border-gold-300 bg-gold-50 px-2 py-0.5 text-[11px] font-bold text-gold-900">
                            <Database className="h-3 w-3 text-gold-700" />
                            <span>{copy.ruleBasedBadge}</span>
                          </span>
                        ) : (
                          <span className="inline-flex items-center gap-1 rounded-full border border-leaf-300 bg-leaf-50 px-2 py-0.5 text-[11px] font-bold text-forest-800">
                            <Bot className="h-3 w-3 text-forest" />
                            <span>{copy.geminiAiBadge}</span>
                          </span>
                        )}
                        {msg.contains_demo_data && <DemoDataBadge />}
                        {(msg.data_sources ?? []).map((src) => (
                          <span
                            key={`${msg.id}-${src.tool}`}
                            className="inline-flex items-center gap-1 rounded-full bg-forest-50 px-2 py-0.5 text-[11px] font-semibold text-forest-800"
                          >
                            <Database className="h-3 w-3 text-leaf-700" />
                            <span>
                              {src.source_table} ({src.record_count})
                            </span>
                          </span>
                        ))}
                      </div>
                    )}
                  </div>
                </div>
              ))
            )}

            {sending && (
              <div className="flex justify-start">
                <div className="inline-flex items-center gap-2 rounded-2xl border border-forest-100 bg-white px-4 py-2.5 text-xs font-semibold text-forest-800 shadow-sm">
                  <Loader2 className="h-4 w-4 animate-spin text-leaf-600" />
                  <span>{copy.thinking}</span>
                </div>
              </div>
            )}

            {pendingCropDraft && (
              <div className="rounded-2xl border-2 border-leaf-500/40 bg-white p-4 shadow-sm">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <p className="text-sm font-extrabold text-forest-900">{copy.draftCardTitle}</p>
                    <p className="text-xs text-slate-500">{copy.draftCardSubtitle}</p>
                  </div>
                  <button
                    type="button"
                    onClick={() => setPendingCropDraft(null)}
                    aria-label={copy.cancelDraftBtn}
                    className="rounded-lg p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
                  >
                    <X className="h-4 w-4" />
                  </button>
                </div>

                <div className="mt-3 grid grid-cols-2 gap-2 rounded-xl bg-offwhite p-3 text-xs sm:grid-cols-3">
                  <div>
                    <span className="text-slate-500">Crop:</span>{' '}
                    <strong className="text-forest-900">
                      {pendingCropDraft.crop_name}
                      {pendingCropDraft.variety ? ` (${pendingCropDraft.variety})` : ''}
                    </strong>
                  </div>
                  <div>
                    <span className="text-slate-500">Category:</span>{' '}
                    <strong>{pendingCropDraft.category}</strong>
                  </div>
                  <div>
                    <span className="text-slate-500">Quantity:</span>{' '}
                    <strong>
                      {pendingCropDraft.quantity} {pendingCropDraft.unit}
                    </strong>
                  </div>
                  <div>
                    <span className="text-slate-500">Min Ask:</span>{' '}
                    <strong>
                      {formatINR(pendingCropDraft.min_price_per_unit)}/{pendingCropDraft.unit}
                    </strong>
                  </div>
                  <div>
                    <span className="text-slate-500">Grade:</span>{' '}
                    <strong>{pendingCropDraft.quality_grade}</strong>
                  </div>
                  <div>
                    <span className="text-slate-500">Location:</span>{' '}
                    <strong>
                      {pendingCropDraft.district}, {pendingCropDraft.state}
                    </strong>
                  </div>
                </div>

                <div className="mt-3 flex flex-wrap items-center gap-2">
                  <button
                    type="button"
                    onClick={() => void handleConfirmCrop()}
                    disabled={confirmingCrop}
                    className="mm-btn-primary px-4 py-2 text-xs"
                  >
                    {confirmingCrop ? (
                      <Loader2 className="h-4 w-4 animate-spin" />
                    ) : (
                      <CheckCircle2 className="h-4 w-4" />
                    )}
                    <span>{copy.confirmCropBtn}</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => setPendingCropDraft(null)}
                    disabled={confirmingCrop}
                    className="mm-btn-secondary px-4 py-2 text-xs"
                  >
                    {copy.cancelDraftBtn}
                  </button>
                </div>
              </div>
            )}

            {createdCrop && (
              <div className="flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-leaf-300 bg-leaf-50 p-3.5 text-xs text-forest-900">
                <div className="flex items-center gap-2">
                  <CheckCircle2 className="h-4 w-4 shrink-0 text-leaf-700" />
                  <span>
                    {copy.createdBanner} <strong>{createdCrop.crop_name}</strong> ({createdCrop.quantity}{' '}
                    {createdCrop.unit})
                  </span>
                </div>
                <Link
                  to={ROUTES.FARMER.CROPS}
                  className="font-bold text-forest underline underline-offset-2 hover:text-leaf-700"
                >
                  {copy.viewMyCrops}
                </Link>
              </div>
            )}

            <div ref={chatEndRef} />
          </div>

          <form
            onSubmit={(e) => {
              e.preventDefault();
              void handleSend();
            }}
            className="flex items-center gap-2 border-t border-forest-100 bg-white p-3"
          >
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder={copy.inputPlaceholder}
              disabled={sending}
              aria-label={copy.inputPlaceholder}
              className="mm-input flex-1"
            />
            <button
              type="submit"
              disabled={sending || !input.trim()}
              className="mm-btn-primary min-h-[42px] px-4 disabled:opacity-50"
            >
              {sending ? <Loader2 className="h-4 w-4 animate-spin" /> : <Send className="h-4 w-4" />}
              <span className="hidden sm:inline">{copy.sendLabel}</span>
            </button>
          </form>
        </div>

        {/* Right Sidebar: Sessions, Prompts, Tools */}
        <div className="space-y-4 lg:col-span-4">
          <div className="mm-card p-5">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-bold text-forest-900">{copy.sessionsTitle}</h2>
              <button
                type="button"
                onClick={() => void refreshSessions(false)}
                className="rounded-lg p-1 text-slate-500 hover:bg-forest-50 hover:text-forest"
                aria-label="Refresh sessions"
              >
                <RefreshCw className={`h-3.5 w-3.5 ${loadingSessions ? 'animate-spin' : ''}`} />
              </button>
            </div>

            {sessions.length === 0 ? (
              <p className="mt-2.5 text-xs text-slate-500">{copy.emptySessions}</p>
            ) : (
              <div className="mt-3 max-h-48 space-y-2 overflow-y-auto pr-1">
                {sessions.map((sess) => (
                  <div
                    key={sess.id}
                    className={`flex items-center justify-between gap-2 rounded-xl border p-2.5 text-xs transition ${
                      activeSessionId === sess.id
                        ? 'border-forest bg-forest-50 text-forest-900'
                        : 'border-forest-100 bg-offwhite text-slate-700 hover:border-leaf'
                    }`}
                  >
                    <button
                      type="button"
                      onClick={() => void loadSessionMessages(sess.id)}
                      className="min-w-0 flex-1 text-left"
                    >
                      <p className="truncate font-bold">{sess.title}</p>
                      <p className="truncate text-[11px] text-slate-500">
                        {sess.message_count} msgs • {sess.language.toUpperCase()}
                      </p>
                    </button>
                    <button
                      type="button"
                      onClick={() => void handleDeleteSession(sess.id)}
                      aria-label={`Delete ${sess.title}`}
                      className="rounded-lg p-1.5 text-slate-400 hover:bg-red-50 hover:text-red-600"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                ))}
              </div>
            )}
          </div>

          <div className="mm-card p-5">
            <h2 className="text-sm font-bold text-forest-900">{copy.suggestedTitle}</h2>
            <div className="mt-3 space-y-2">
              {SUGGESTED_PROMPTS[language].map((prompt) => (
                <button
                  key={prompt}
                  type="button"
                  disabled={sending}
                  onClick={() => void handleSend(prompt)}
                  className="w-full rounded-xl border border-forest-100 bg-offwhite p-3 text-left text-xs font-medium text-forest-900 transition hover:border-leaf hover:bg-forest-50 disabled:opacity-50"
                >
                  {prompt}
                </button>
              ))}
            </div>
          </div>

          <div className="mm-card p-5">
            <div className="flex items-center gap-2 text-sm font-bold text-forest-900">
              <Database className="h-4 w-4 text-leaf-600" />
              <span>{copy.toolsTitle}</span>
            </div>
            <ul className="mt-2.5 space-y-1.5 text-xs text-slate-600">
              {copy.toolItems.map((item) => (
                <li key={item}>• {item}</li>
              ))}
            </ul>
          </div>
        </div>
      </div>
    </DashboardLayout>
  );
};
