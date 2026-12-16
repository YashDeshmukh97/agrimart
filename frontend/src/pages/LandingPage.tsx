import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  ArrowRight,
  Bot,
  CheckCircle2,
  MapPin,
  ShieldCheck,
  Sprout,
  TrendingUp,
  Users,
} from 'lucide-react';
import { getMandiPriceSummary, MandiPriceSummary } from '../api/mandis';
import { GroupPoolSummary, listPools } from '../api/pools';
import { Footer } from '../components/layout/Footer';
import { Navbar } from '../components/layout/Navbar';
import { DemoDataBadge } from '../components/ui/DemoDataBadge';
import { FreshnessBadge } from '../components/ui/FreshnessBadge';
import { MandiPriceTrendChart } from '../components/charts/MandiPriceCharts';
import { useAuth } from '../context/AuthContext';
import { useLanguage } from '../context/LanguageContext';
import { demoCropListings, demoGroupPools } from '../data/demoData';
import { getRoleDashboardPath, ROUTES } from '../routes/routeConfig';
import { formatINR } from '../utils/formatters';

export const LandingPage: React.FC = () => {
  const { t, language } = useLanguage();
  const { user, isAuthenticated } = useAuth();
  const [mandiSummary, setMandiSummary] = useState<MandiPriceSummary | null>(null);
  const [livePool, setLivePool] = useState<GroupPoolSummary | null>(null);

  useEffect(() => {
    let active = true;
    getMandiPriceSummary({ include_demo: false })
      .then((res) => {
        if (active) setMandiSummary(res);
      })
      .catch(() => {
        if (active) setMandiSummary(null);
      });
    listPools({ page_size: 1 })
      .then((res) => {
        if (active && res.items.length > 0) setLivePool(res.items[0]);
      })
      .catch(() => {
        if (active) setLivePool(null);
      });
    return () => {
      active = false;
    };
  }, []);

  const featuredListings = demoCropListings.slice(0, 3);
  const featuredPool = demoGroupPools[0];
  const heroPrice = mandiSummary?.latest_prices?.[0] ?? null;

  const farmerTarget =
    isAuthenticated && user?.role === 'farmer'
      ? ROUTES.FARMER.DASHBOARD
      : `${ROUTES.PUBLIC.REGISTER}?role=farmer`;
  const buyerTarget =
    isAuthenticated && user?.role === 'buyer'
      ? ROUTES.BUYER.DASHBOARD
      : `${ROUTES.PUBLIC.REGISTER}?role=buyer`;
  const marketplaceTarget =
    isAuthenticated && user
      ? user.role === 'buyer'
        ? ROUTES.BUYER.MARKETPLACE
        : ROUTES.FARMER.MARKETPLACE
      : ROUTES.PUBLIC.LOGIN;

  return (
    <div className="flex min-h-screen flex-col bg-offwhite">
      <Navbar variant="public" />

      <main className="flex-1">
        {/* Hero Section */}
        <section className="relative overflow-hidden bg-gradient-to-br from-forest-900 via-forest to-leaf-700 py-16 text-white sm:py-24">
          <div className="mx-auto grid max-w-7xl grid-cols-1 items-center gap-12 px-4 sm:px-6 lg:grid-cols-12 lg:px-8">
            <div className="lg:col-span-7">
              <span className="inline-flex items-center gap-2 rounded-full border border-gold/40 bg-forest-800/80 px-4 py-1.5 text-xs font-bold text-gold-200">
                <Sprout className="h-4 w-4 text-gold" />
                {t.landing.badge}
              </span>
              <h1 className="mt-5 text-3xl font-extrabold leading-tight tracking-tight sm:text-5xl">
                {t.landing.heroTitle}
              </h1>
              <p className="mt-5 max-w-2xl text-base leading-relaxed text-forest-100 sm:text-lg">
                {t.landing.heroSubtitle}
              </p>

              <div className="mt-8 flex flex-wrap items-center gap-3.5">
                <Link to={farmerTarget} className="mm-btn-gold">
                  <span>{isAuthenticated && user?.role === 'farmer' ? t.nav.dashboard : t.landingExtras.joinAsFarmer}</span>
                  <ArrowRight className="h-4 w-4" />
                </Link>
                <Link
                  to={buyerTarget}
                  className="inline-flex min-h-[44px] items-center justify-center gap-2 rounded-xl border border-white/30 bg-white/10 px-5 py-2.5 text-sm font-semibold text-white backdrop-blur transition hover:bg-white/20"
                >
                  <span>{isAuthenticated && user?.role === 'buyer' ? t.nav.dashboard : t.landingExtras.joinAsBuyer}</span>
                </Link>
                <Link
                  to={isAuthenticated && user ? getRoleDashboardPath(user.role) : ROUTES.PUBLIC.LOGIN}
                  className="inline-flex min-h-[44px] items-center justify-center px-3 py-2 text-sm font-semibold text-gold-200 underline-offset-4 hover:underline"
                >
                  {isAuthenticated ? t.landingExtras.openDashboard : t.nav.login}
                </Link>
              </div>
            </div>

            <div className="lg:col-span-5">
              <div className="rounded-3xl border border-white/15 bg-white/10 p-6 shadow-elevated backdrop-blur-md">
                {heroPrice ? (
                  <>
                    <div className="mb-4 flex items-center justify-between gap-2">
                      <div>
                        <p className="text-xs font-bold uppercase tracking-wider text-gold-200">
                          {t.mandi.landingLiveBadge}
                        </p>
                        <p className="text-lg font-bold text-white">
                          {heroPrice.mandi_name} • {heroPrice.crop_name}
                        </p>
                      </div>
                      <FreshnessBadge
                        status={heroPrice.freshness_status}
                        ageDays={heroPrice.age_days}
                      />
                    </div>

                    <div className="grid grid-cols-3 gap-3">
                      <div className="rounded-2xl bg-forest-900/60 p-3.5">
                        <p className="text-[11px] text-forest-200">{t.mandi.minPriceLabel}</p>
                        <p className="mt-1 text-lg font-extrabold text-white">
                          {formatINR(Number(heroPrice.min_price), language)}
                        </p>
                      </div>
                      <div className="rounded-2xl border border-gold/40 bg-forest-900/80 p-3.5">
                        <p className="text-[11px] text-gold-200">{t.mandi.modalPriceLabel}</p>
                        <p className="mt-1 text-lg font-extrabold text-gold">
                          {formatINR(Number(heroPrice.modal_price), language)}
                        </p>
                      </div>
                      <div className="rounded-2xl bg-forest-900/60 p-3.5">
                        <p className="text-[11px] text-forest-200">{t.mandi.maxPriceLabel}</p>
                        <p className="mt-1 text-lg font-extrabold text-white">
                          {formatINR(Number(heroPrice.max_price), language)}
                        </p>
                      </div>
                    </div>

                    <p className="mt-3 text-[11px] text-forest-100">
                      {t.mandi.recordedLabel}: {heroPrice.recorded_date} • {t.mandi.sourceLabel}:{' '}
                      {heroPrice.source}
                    </p>
                  </>
                ) : (
                  <div className="rounded-2xl border border-white/15 bg-forest-900/50 p-4">
                    <div className="flex items-center justify-between gap-2">
                      <p className="text-xs font-bold uppercase tracking-wider text-gold-200">
                        {t.mandi.landingLiveBadge}
                      </p>
                      <FreshnessBadge status="UNAVAILABLE" />
                    </div>
                    <p className="mt-2 text-base font-bold text-white">
                      {t.mandi.landingUnavailableTitle}
                    </p>
                    <p className="mt-1 text-xs leading-relaxed text-forest-100">
                      {t.mandi.landingUnavailableDesc}
                    </p>
                  </div>
                )}

                {livePool ? (
                  <div className="mt-4 rounded-2xl bg-white/95 p-4 text-slate-900">
                    <div className="flex items-center justify-between text-xs font-semibold text-forest-800">
                      <span>{livePool.title}</span>
                      <span>
                        {livePool.current_quantity}/{livePool.target_quantity} {livePool.unit}
                      </span>
                    </div>
                    <div className="mt-2 h-2.5 w-full overflow-hidden rounded-full bg-forest-100">
                      <div
                        className="h-full rounded-full bg-leaf"
                        style={{
                          width: `${Math.min(100, Math.round(Number(livePool.fill_percentage)))}%`,
                        }}
                      />
                    </div>
                    <p className="mt-2 text-[11px] text-slate-600">
                      {livePool.member_count} {t.landingExtras.farmersPooled} • {t.landingExtras.targetLabel}{' '}
                      {formatINR(Number(livePool.target_price_per_unit), language)}/{livePool.unit}
                    </p>
                  </div>
                ) : (
                  <div className="mt-4 rounded-2xl bg-white/95 p-4 text-slate-900">
                    <div className="flex flex-wrap items-center justify-between gap-2 text-xs font-semibold text-forest-800">
                      <span className="inline-flex items-center gap-2">
                        <span>{t.landingExtras.sampleCollectivePool} {featuredPool.cropName}</span>
                        <DemoDataBadge />
                      </span>
                      <span>
                        {featuredPool.currentQuantity}/{featuredPool.targetQuantity} {featuredPool.unit}
                      </span>
                    </div>
                    <div className="mt-2 h-2.5 w-full overflow-hidden rounded-full bg-forest-100">
                      <div
                        className="h-full rounded-full bg-leaf"
                        style={{
                          width: `${Math.round(
                            (featuredPool.currentQuantity / featuredPool.targetQuantity) * 100
                          )}%`,
                        }}
                      />
                    </div>
                    <p className="mt-2 text-[11px] text-slate-600">
                      {featuredPool.memberCount} {t.landingExtras.farmersPooled} • {t.landingExtras.targetLabel}{' '}
                      {formatINR(featuredPool.targetPricePerUnit, language)}/{featuredPool.unit}
                    </p>
                  </div>
                )}
              </div>
            </div>
          </div>
        </section>

        {/* Platform Introduction */}
        <section className="mx-auto max-w-7xl px-4 py-14 sm:px-6 lg:px-8">
          <div className="mx-auto max-w-3xl text-center">
            <span className="text-xs font-bold uppercase tracking-widest text-leaf-600">
              {t.landingExtras.platformLabel}
            </span>
            <h2 className="mt-2 text-2xl font-extrabold text-forest-900 sm:text-3xl">
              {t.landing.introTitle}
            </h2>
            <p className="mt-3 text-base text-slate-600">{t.landing.introDesc}</p>
          </div>
        </section>

        {/* How Agrimart Works */}
        <section className="border-y border-forest-100 bg-white py-14">
          <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
            <h2 className="text-center text-2xl font-extrabold text-forest-900 sm:text-3xl">
              {t.landing.howItWorksTitle}
            </h2>
            <div className="mt-10 grid grid-cols-1 gap-6 sm:grid-cols-2 lg:grid-cols-4">
              {t.landing.howSteps.map((item) => (
                <div key={item.step} className="mm-card flex flex-col p-6">
                  <span className="inline-flex h-10 w-10 items-center justify-center rounded-xl bg-forest text-sm font-extrabold text-gold">
                    {item.step}
                  </span>
                  <h3 className="mt-4 text-base font-bold text-forest-900">{item.title}</h3>
                  <p className="mt-2 text-sm leading-relaxed text-slate-600">{item.desc}</p>
                </div>
              ))}
            </div>
          </div>
        </section>

        {/* Farmer & Buyer Benefits */}
        <section className="mx-auto max-w-7xl px-4 py-14 sm:px-6 lg:px-8">
          <div className="grid grid-cols-1 gap-8 lg:grid-cols-2">
            <div className="mm-card border-l-4 border-l-forest p-7">
              <div className="flex items-center gap-3">
                <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-forest-50 text-forest">
                  <Sprout className="h-6 w-6" />
                </div>
                <h2 className="text-xl font-extrabold text-forest-900">
                  {t.landing.farmerBenefitsTitle}
                </h2>
              </div>
              <ul className="mt-5 space-y-3.5">
                {t.landing.farmerBenefits.map((benefit) => (
                  <li key={benefit} className="flex items-start gap-3 text-sm text-slate-700">
                    <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-leaf-600" />
                    <span>{benefit}</span>
                  </li>
                ))}
              </ul>
              <div className="mt-6">
                <Link to={farmerTarget} className="mm-btn-primary">
                  {isAuthenticated && user?.role === 'farmer' ? t.nav.dashboard : t.landingExtras.registerAsFarmer}
                </Link>
              </div>
            </div>

            <div className="mm-card border-l-4 border-l-gold p-7">
              <div className="flex items-center gap-3">
                <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-gold-100 text-gold-700">
                  <ShieldCheck className="h-6 w-6" />
                </div>
                <h2 className="text-xl font-extrabold text-forest-900">
                  {t.landing.buyerBenefitsTitle}
                </h2>
              </div>
              <ul className="mt-5 space-y-3.5">
                {t.landing.buyerBenefits.map((benefit) => (
                  <li key={benefit} className="flex items-start gap-3 text-sm text-slate-700">
                    <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-gold-600" />
                    <span>{benefit}</span>
                  </li>
                ))}
              </ul>
              <div className="mt-6">
                <Link to={buyerTarget} className="mm-btn-gold">
                  {isAuthenticated && user?.role === 'buyer' ? t.nav.dashboard : t.landingExtras.registerAsBuyer}
                </Link>
              </div>
            </div>
          </div>
        </section>

        {/* Marketplace Preview */}
        <section className="border-y border-forest-100 bg-white py-14">
          <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
            <div className="flex flex-wrap items-end justify-between gap-4">
              <div>
                <div className="flex items-center gap-2.5">
                  <h2 className="text-2xl font-extrabold text-forest-900 sm:text-3xl">
                    {t.landing.marketPreviewTitle}
                  </h2>
                  <DemoDataBadge />
                </div>
                <p className="mt-1.5 text-sm text-slate-600">{t.landing.marketPreviewDesc}</p>
              </div>
              <Link to={marketplaceTarget} className="mm-btn-secondary">
                <span>{isAuthenticated ? t.landingExtras.openFullMarketplace : t.landingExtras.signInForMarketplace}</span>
                <ArrowRight className="h-4 w-4" />
              </Link>
            </div>

            <div className="mt-8 grid grid-cols-1 gap-6 md:grid-cols-3">
              {featuredListings.map((crop) => (
                <div key={crop.id} className="mm-card flex flex-col justify-between p-5">
                  <div>
                    <div className="flex items-center justify-between gap-2">
                      <span className="rounded-lg bg-forest-50 px-2.5 py-1 text-xs font-bold text-forest">
                        {crop.category} • {t.landingExtras.gradeLabel} {crop.qualityGrade}
                      </span>
                      <DemoDataBadge />
                    </div>
                    <h3 className="mt-3 text-lg font-extrabold text-forest-900">
                      {crop.cropName} ({crop.variety})
                    </h3>
                    <p className="mt-1 flex items-center gap-1.5 text-xs text-slate-500">
                      <MapPin className="h-3.5 w-3.5 text-leaf-600" />
                      {crop.district}, {crop.state} • {crop.farmerName}
                    </p>
                    <p className="mt-3 text-sm text-slate-600">{crop.description}</p>
                  </div>

                  <div className="mt-5 flex items-center justify-between border-t border-slate-100 pt-4">
                    <div>
                      <p className="text-xs text-slate-500">{t.landingExtras.minAskDemo}</p>
                      <p className="text-base font-extrabold text-forest">
                        {formatINR(crop.minPricePerUnit, language)} / {crop.unit}
                      </p>
                    </div>
                    <div className="text-right">
                      <p className="text-xs text-slate-500">{t.landingExtras.availableLabel}</p>
                      <p className="text-sm font-bold text-slate-800">
                        {crop.quantity} {crop.unit}
                      </p>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </section>

        {/* Group Selling + Price Intelligence + Kisan Sahayak */}
        <section className="mx-auto max-w-7xl px-4 py-14 sm:px-6 lg:px-8">
          <div className="grid grid-cols-1 gap-8 lg:grid-cols-12">
            <div className="space-y-6 lg:col-span-5">
              <div className="mm-card p-6">
                <div className="flex items-center gap-3">
                  <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-leaf-100 text-forest">
                    <Users className="h-6 w-6" />
                  </div>
                  <h2 className="text-xl font-extrabold text-forest-900">
                    {t.landing.groupSellingTitle}
                  </h2>
                </div>
                <p className="mt-3 text-sm leading-relaxed text-slate-600">
                  {t.landing.groupSellingDesc}
                </p>
                <div className="mt-4">
                  <Link to={farmerTarget} className="mm-btn-secondary">
                    {isAuthenticated && user?.role === 'farmer' ? t.landingExtras.openGroupSelling : t.landingExtras.joinToPoolCrops}
                  </Link>
                </div>
              </div>

              <div className="mm-card bg-forest p-6 text-white">
                <div className="flex items-center gap-3">
                  <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-gold text-forest-900">
                    <Bot className="h-6 w-6" />
                  </div>
                  <div>
                    <h2 className="text-xl font-extrabold">{t.landing.aiTitle}</h2>
                    <p className="text-xs font-semibold text-gold-200">{t.landing.aiLanguages}</p>
                  </div>
                </div>
                <p className="mt-3 text-sm leading-relaxed text-forest-100">{t.landing.aiDesc}</p>
                <div className="mt-5">
                  <Link
                    to={isAuthenticated && user?.role === 'farmer' ? ROUTES.FARMER.ASSISTANT : farmerTarget}
                    className="mm-btn-gold"
                  >
                    {isAuthenticated && user?.role === 'farmer' ? t.landingExtras.openKisanSahayak : t.landingExtras.joinToUseKisanSahayak}
                  </Link>
                </div>
              </div>
            </div>

            <div className="lg:col-span-7">
              <div className="mb-3 flex items-center justify-between gap-2 text-sm font-bold text-forest-900">
                <span className="inline-flex items-center gap-2">
                  <TrendingUp className="h-4 w-4 text-leaf-600" />
                  <span>{t.mandi.landingLiveBadge}</span>
                </span>
                {isAuthenticated && user?.role === 'farmer' && (
                  <Link to={ROUTES.FARMER.PRICES} className="text-xs font-bold text-forest hover:underline">
                    {t.mandi.landingOpenPricesBtn} →
                  </Link>
                )}
              </div>
              <MandiPriceTrendChart data={mandiSummary?.trend ?? []} />
            </div>
          </div>
        </section>

        {/* Final CTA */}
        <section className="bg-forest-800 py-14 text-white">
          <div className="mx-auto max-w-4xl px-4 text-center sm:px-6 lg:px-8">
            <h2 className="text-2xl font-extrabold sm:text-3xl">{t.landing.finalCtaTitle}</h2>
            <p className="mt-3 text-sm text-forest-100 sm:text-base">{t.landing.finalCtaDesc}</p>
            <div className="mt-7 flex flex-wrap justify-center gap-3">
              <Link to={farmerTarget} className="mm-btn-gold">
                {isAuthenticated && user?.role === 'farmer' ? t.nav.dashboard : t.landingExtras.registerAsFarmer}
              </Link>
              <Link
                to={buyerTarget}
                className="inline-flex min-h-[44px] items-center justify-center rounded-xl bg-leaf px-5 py-2.5 text-sm font-semibold text-white transition hover:bg-leaf-600"
              >
                {isAuthenticated && user?.role === 'buyer' ? t.nav.dashboard : t.landingExtras.registerAsBuyer}
              </Link>
              <Link
                to={isAuthenticated && user ? getRoleDashboardPath(user.role) : ROUTES.PUBLIC.LOGIN}
                className="inline-flex min-h-[44px] items-center justify-center rounded-xl border border-white/30 px-5 py-2.5 text-sm font-semibold text-white transition hover:bg-white/10"
              >
                {isAuthenticated ? t.nav.dashboard : t.nav.login}
              </Link>
            </div>
          </div>
        </section>
      </main>

      <Footer />
    </div>
  );
};
