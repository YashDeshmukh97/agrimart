import React, { useState } from 'react';
import { Bot, Database, Info, Send } from 'lucide-react';
import { DashboardLayout } from '../../components/layout/DashboardLayout';
import { DemoDataBadge } from '../../components/ui/DemoDataBadge';
import { PageHeader } from '../../components/ui/PageHeader';
import { useLanguage } from '../../context/LanguageContext';
import { useToast } from '../../context/ToastContext';
import { LanguageCode } from '../../types';

interface AssistantPreviewMessage {
  id: string;
  sender: 'user' | 'system';
  text: string;
  language: LanguageCode;
}

const SAMPLE_PROMPTS: Record<LanguageCode, string[]> = {
  en: [
    'What is the latest Onion modal price in Nashik mandi?',
    'Are there active buyers looking for Grade-A Wheat?',
    'How should I store Rabi onions to reduce moisture loss?',
  ],
  hi: [
    'नाशिक मंडी में प्याज का ताज़ा मोडल भाव क्या है?',
    'क्या ग्रेड-ए गेहूं के लिए सक्रिय खरीदार उपलब्ध हैं?',
    'रबी प्याज को नमी से बचाने के लिए कैसे स्टोर करें?',
  ],
  mr: [
    'नाशिक मंडीमध्ये कांद्याचा ताजा मोडल भाव काय आहे?',
    'ग्रेड-ए गव्हासाठी सक्रिय खरेदीदार उपलब्ध आहेत का?',
    'रब्बी कांदा साठवणुकीसाठी कोणती काळजी घ्यावी?',
  ],
};

export const FarmerAssistantPage: React.FC = () => {
  const { language, setLanguage } = useLanguage();
  const { showToast } = useToast();
  const [input, setInput] = useState('');
  const [messages, setMessages] = useState<AssistantPreviewMessage[]>([
    {
      id: 'init-1',
      sender: 'system',
      language: 'en',
      text: 'Kisan Sahayak AI is configured for Hindi, Marathi, and English. In Phase 9, every mandi price or buyer query will invoke grounded backend PostgreSQL tools via the Google Gemini API—never fabricated prices.',
    },
  ]);

  const handleSend = (promptText?: string) => {
    const query = (promptText ?? input).trim();
    if (!query) return;

    const userMsg: AssistantPreviewMessage = {
      id: `u-${Date.now()}`,
      sender: 'user',
      language,
      text: query,
    };

    const honestPendingReply: AssistantPreviewMessage = {
      id: `s-${Date.now() + 1}`,
      sender: 'system',
      language,
      text: `[Phase 9 Backend Pending] Query received in "${language.toUpperCase()}". Live Gemini 4 Hydrogen + PostgreSQL tool execution (POST /api/v1/ai/chat) is not connected yet in Phase 1, so no mandi price or buyer availability is invented here.`,
    };

    setMessages((prev) => [...prev, userMsg, honestPendingReply]);
    if (!promptText) setInput('');

    showToast({
      type: 'info',
      title: 'Kisan Sahayak Backend Pending (Phase 9)',
      description: 'Live Gemini tool-calling connects in Phase 9. No prices were fabricated.',
    });
  };

  return (
    <DashboardLayout role="farmer">
      <PageHeader
        title="Kisan Sahayak AI"
        subtitle="Multilingual AI assistant (Hindi, Marathi, English) grounded in backend PostgreSQL market & buyer APIs."
        showDemoBadge
      />

      <div className="mb-5 flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-gold-300 bg-gold-50 p-4 text-xs text-gold-700">
        <div className="flex items-start gap-2.5">
          <Info className="mt-0.5 h-4 w-4 shrink-0" />
          <p>
            <strong>Strict Grounding Rule:</strong> In Phase 1, Kisan Sahayak displays the multilingual UI shell only and refuses to invent live mandi prices or buyer counts until Phase 9 connects the FastAPI + Gemini API service.
          </p>
        </div>
        <div className="flex items-center gap-1.5">
          {(['en', 'hi', 'mr'] as const).map((lang) => (
            <button
              key={lang}
              type="button"
              onClick={() => setLanguage(lang)}
              className={`rounded-lg px-3 py-1.5 text-xs font-bold transition ${
                language === lang
                  ? 'bg-forest text-white'
                  : 'border border-gold-300 bg-white text-forest-900'
              }`}
            >
              {lang === 'en' ? 'English' : lang === 'hi' ? 'हिन्दी' : 'मराठी'}
            </button>
          ))}
        </div>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <div className="mm-card flex h-[500px] flex-col justify-between overflow-hidden lg:col-span-8">
          <div className="flex items-center justify-between border-b border-forest-100 bg-forest px-5 py-3.5 text-white">
            <div className="flex items-center gap-2.5">
              <Bot className="h-5 w-5 text-gold" />
              <div>
                <p className="text-sm font-bold">Kisan Sahayak</p>
                <p className="text-[11px] text-forest-200">Hindi • Marathi • English</p>
              </div>
            </div>
            <DemoDataBadge label="UI Preview" />
          </div>

          <div className="flex-1 space-y-3 overflow-y-auto bg-offwhite p-4">
            {messages.map((msg) => (
              <div
                key={msg.id}
                className={`flex ${msg.sender === 'user' ? 'justify-end' : 'justify-start'}`}
              >
                <div
                  className={`max-w-[85%] rounded-2xl px-4 py-3 text-sm leading-relaxed shadow-sm ${
                    msg.sender === 'user'
                      ? 'bg-forest text-white'
                      : 'border border-forest-100 bg-white text-slate-800'
                  }`}
                >
                  {msg.text}
                </div>
              </div>
            ))}
          </div>

          <form
            onSubmit={(e) => {
              e.preventDefault();
              handleSend();
            }}
            className="flex items-center gap-2 border-t border-forest-100 bg-white p-3"
          >
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Ask about mandi prices, buyers, or farming..."
              className="mm-input flex-1"
            />
            <button type="submit" className="mm-btn-primary px-4">
              <Send className="h-4 w-4" />
              <span className="hidden sm:inline">Send</span>
            </button>
          </form>
        </div>

        <div className="space-y-4 lg:col-span-4">
          <div className="mm-card p-5">
            <h2 className="text-sm font-bold text-forest-900">Sample Multilingual Prompts</h2>
            <p className="mt-1 text-xs text-slate-500">
              Click any prompt to test the Phase 1 chat input flow:
            </p>
            <div className="mt-3 space-y-2">
              {SAMPLE_PROMPTS[language].map((prompt) => (
                <button
                  key={prompt}
                  type="button"
                  onClick={() => handleSend(prompt)}
                  className="w-full rounded-xl border border-forest-100 bg-offwhite p-3 text-left text-xs font-medium text-forest-900 transition hover:border-leaf hover:bg-forest-50"
                >
                  {prompt}
                </button>
              ))}
            </div>
          </div>

          <div className="mm-card p-5">
            <div className="flex items-center gap-2 text-sm font-bold text-forest-900">
              <Database className="h-4 w-4 text-leaf-600" />
              <span>Phase 9 Grounding Tools</span>
            </div>
            <ul className="mt-2.5 space-y-2 text-xs text-slate-600">
              <li>
                • <code className="rounded bg-forest-50 px-1.5 py-0.5 font-mono text-[11px] font-semibold text-forest-800">query_mandi_prices</code> — PostgreSQL APMC rates
              </li>
              <li>
                • <code className="rounded bg-forest-50 px-1.5 py-0.5 font-mono text-[11px] font-semibold text-forest-800">query_marketplace_listings</code> — Active crop supply
              </li>
              <li>
                • <code className="rounded bg-forest-50 px-1.5 py-0.5 font-mono text-[11px] font-semibold text-forest-800">query_buyer_demand</code> — Active buyer preferences
              </li>
              <li>
                • <code className="rounded bg-forest-50 px-1.5 py-0.5 font-mono text-[11px] font-semibold text-forest-800">query_group_pools</code> — Open collective pools
              </li>
              <li>
                • <code className="rounded bg-forest-50 px-1.5 py-0.5 font-mono text-[11px] font-semibold text-forest-800">query_my_account_summary</code> — User listings & orders
              </li>
            </ul>
          </div>
        </div>
      </div>
    </DashboardLayout>
  );
};
