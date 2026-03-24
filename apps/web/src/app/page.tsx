"use client";

import { useState, useEffect, useCallback, useMemo } from "react";
import {
  fetchPortfolio,
  fetchTrendingMarketNews,
  fetchMarketNewsSummary,
  fetchMajorMarketDates,
  fetchCommodities,
  fetchSectorAllocation,
  fetchRiskAnalysis,
  fetchMonteCarlo,
  createHolding,
  updateHolding,
  deleteHolding,
  PortfolioSummary,
  CommoditiesResponse,
  SectorAllocationItem,
  RiskAnalysisResponse,
  MonteCarloResponse,
  Holding,
  HoldingCreate,
  HoldingUpdate,
  NewsArticle,
  MajorMarketDate,
  StockQuote,
} from "@/lib/api";
import PortfolioSummaryCards from "@/components/PortfolioSummaryCards";
import HoldingsTable from "@/components/HoldingsTable";
import AllocationChart from "@/components/AllocationChart";
import HoldingModal from "@/components/HoldingModal";
import NewsFeed from "@/components/NewsFeed";
import RiskDashboard from "@/components/RiskDashboard";
import SectorAllocationChart from "@/components/SectorAllocationChart";
import AIChatPanel from "@/components/AIChatPanel";
import { Plus, RefreshCw, TrendingUp } from "lucide-react";
import { useCurrency } from "@/components/CurrencyProvider";

const LIVE_MARKET_TICKERS = ["CL=F", "GC=F", "SI=F", "^GSPC"] as const;

interface LivePriceMessage {
  type: string;
  timestamp?: string;
  quotes?: Record<string, StockQuote>;
}

function round2(value: number): number {
  return Math.round(value * 100) / 100;
}

function safeNumber(value: unknown): number | null {
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

function getWsBaseUrl(): string {
  const configured = (process.env.NEXT_PUBLIC_API_URL || "").trim();
  if (configured) {
    const base = configured.replace(/\/+$/, "");
    if (base.startsWith("https://")) return `wss://${base.slice("https://".length)}`;
    if (base.startsWith("http://")) return `ws://${base.slice("http://".length)}`;
    if (base.startsWith("wss://") || base.startsWith("ws://")) return base;
    return `ws://${base}`;
  }

  if (typeof window !== "undefined") {
    const protocol = window.location.protocol === "https:" ? "wss" : "ws";
    return `${protocol}://${window.location.hostname}:8000`;
  }

  return "ws://localhost:8000";
}

function applyLiveQuotesToPortfolio(
  prev: PortfolioSummary,
  quotes: Record<string, StockQuote>,
): PortfolioSummary {
  const holdings = prev.holdings.map((holding) => {
    const quote = quotes[holding.ticker.toUpperCase()];
    if (!quote) return holding;

    const currentPrice = safeNumber(quote.price);
    if (currentPrice == null) return holding;

    const quantity = Number(holding.quantity) || 0;
    const costBasis = holding.cost_basis ?? quantity * holding.avg_cost;
    const marketValue = quantity * currentPrice;
    const gainLoss = marketValue - costBasis;
    const change = safeNumber(quote.change);
    const changePct = safeNumber(quote.change_pct);
    const dailyGainLoss = change == null ? null : quantity * change;

    return {
      ...holding,
      current_price: currentPrice,
      market_value: round2(marketValue),
      cost_basis: round2(costBasis),
      gain_loss: round2(gainLoss),
      gain_loss_pct: costBasis > 0 ? round2((gainLoss / costBasis) * 100) : null,
      daily_gain_loss: dailyGainLoss == null ? null : round2(dailyGainLoss),
      daily_gain_loss_pct: changePct,
      market_source: quote.source ?? holding.market_source ?? null,
    };
  });

  let totalValue = 0;
  let totalCost = 0;
  let totalDailyGain = 0;
  let totalValuePrev = 0;

  for (const holding of holdings) {
    const quantity = Number(holding.quantity) || 0;
    const costBasis = holding.cost_basis ?? quantity * holding.avg_cost;
    const marketValue = holding.market_value ?? costBasis;
    const dailyGainLoss = holding.daily_gain_loss;

    totalCost += costBasis;
    totalValue += marketValue;

    if (dailyGainLoss != null) {
      totalDailyGain += dailyGainLoss;
      totalValuePrev += marketValue - dailyGainLoss;
    } else {
      totalValuePrev += marketValue;
    }
  }

  const totalGainLoss = totalValue - totalCost;

  return {
    ...prev,
    holdings,
    total_value: round2(totalValue),
    total_cost: round2(totalCost),
    total_gain_loss: round2(totalGainLoss),
    total_gain_loss_pct: totalCost > 0 ? round2((totalGainLoss / totalCost) * 100) : 0,
    total_daily_gain_loss: round2(totalDailyGain),
    total_daily_gain_loss_pct: totalValuePrev > 0 ? round2((totalDailyGain / totalValuePrev) * 100) : 0,
  };
}

function applyLiveQuotesToCommodities(
  prev: CommoditiesResponse | null,
  quotes: Record<string, StockQuote>,
): CommoditiesResponse {
  return {
    oil: quotes["CL=F"] ?? prev?.oil ?? null,
    gold: quotes["GC=F"] ?? prev?.gold ?? null,
    silver: quotes["SI=F"] ?? prev?.silver ?? null,
    sp500: quotes["^GSPC"] ?? prev?.sp500 ?? null,
  };
}

export default function DashboardPage() {
  const [portfolio, setPortfolio] = useState<PortfolioSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [news, setNews] = useState<NewsArticle[]>([]);
  const [marketBrief, setMarketBrief] = useState<string>("");
  const [marketBriefLoading, setMarketBriefLoading] = useState(false);
  const [marketBriefError, setMarketBriefError] = useState("");
  const [majorDates, setMajorDates] = useState<MajorMarketDate[]>([]);
  const [commodities, setCommodities] = useState<CommoditiesResponse | null>(null);
  const [sectorAllocation, setSectorAllocation] = useState<SectorAllocationItem[] | null>(null);
  const [risk, setRisk] = useState<RiskAnalysisResponse | null>(null);
  const [monteCarlo, setMonteCarlo] = useState<MonteCarloResponse | null>(null);
  const [riskLoading, setRiskLoading] = useState(false);
  const [riskError, setRiskError] = useState("");
  const [bulkEditMode, setBulkEditMode] = useState(false);

  // Modal state
  const [modalOpen, setModalOpen] = useState(false);
  const [editingHolding, setEditingHolding] = useState<Holding | null>(null);

  const { currency, setCurrency } = useCurrency();

  const loadRiskAnalytics = useCallback(async () => {
    setRiskLoading(true);
    setRiskError("");
    try {
      const [riskData, monteCarloData] = await Promise.all([
        fetchRiskAnalysis(),
        fetchMonteCarlo(252, 1500),
      ]);
      setRisk(riskData);
      setMonteCarlo(monteCarloData);
    } catch {
      setRiskError("Could not load risk analytics.");
    } finally {
      setRiskLoading(false);
    }
  }, []);

  const loadMarketBrief = useCallback(async () => {
    setMarketBriefLoading(true);
    setMarketBriefError("");
    try {
      const text = await fetchMarketNewsSummary();
      setMarketBrief(text || "");
    } catch {
      setMarketBriefError("Could not generate AI market brief.");
    } finally {
      setMarketBriefLoading(false);
    }
  }, []);

  const loadPortfolio = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const data = await fetchPortfolio();
      setPortfolio(data);

      // Fetch analytics in the background (non-blocking)
      loadRiskAnalytics().catch(() => { });

      // Fetch commodities in the background (non-blocking)
      fetchCommodities().then(setCommodities).catch(() => { });

      // Fetch sector/category allocation in the background (non-blocking)
      fetchSectorAllocation().then((res) => setSectorAllocation(res.sectors)).catch(() => { });

      // Fetch trending market news in the background (non-blocking)
      fetchTrendingMarketNews(20).then(setNews).catch(() => { });
      loadMarketBrief().catch(() => { });
      fetchMajorMarketDates(21, 8).then(setMajorDates).catch(() => { });
    } catch {
      setError("Could not connect to the API. Make sure the backend is running on port 8000.");
    } finally {
      setLoading(false);
    }
  }, [loadMarketBrief, loadRiskAnalytics]);

  useEffect(() => {
    loadPortfolio();
  }, [loadPortfolio]);

  const streamTickers = useMemo(() => {
    const holdingTickers = (portfolio?.holdings || []).map((h) => h.ticker.toUpperCase());
    return Array.from(new Set([...holdingTickers, ...LIVE_MARKET_TICKERS])).sort();
  }, [portfolio?.holdings]);

  const streamTickersKey = streamTickers.join(",");

  useEffect(() => {
    if (!streamTickersKey) return;

    const wsBase = getWsBaseUrl();
    const wsUrl = `${wsBase}/ws/prices?tickers=${encodeURIComponent(streamTickersKey)}&interval=8`;

    let socket: WebSocket | null = null;
    let reconnectTimer: ReturnType<typeof setTimeout> | null = null;
    let cancelled = false;

    const connect = () => {
      if (cancelled) return;
      socket = new WebSocket(wsUrl);

      socket.onmessage = (event) => {
        try {
          const message = JSON.parse(event.data) as LivePriceMessage;
          if (message.type !== "price_update" || !message.quotes) return;

          setPortfolio((prev) => (prev ? applyLiveQuotesToPortfolio(prev, message.quotes as Record<string, StockQuote>) : prev));
          setCommodities((prev) => applyLiveQuotesToCommodities(prev, message.quotes as Record<string, StockQuote>));
        } catch {
          // Ignore malformed WS payloads.
        }
      };

      socket.onclose = () => {
        if (cancelled) return;
        reconnectTimer = setTimeout(connect, 3000);
      };

      socket.onerror = () => {
        socket?.close();
      };
    };

    connect();

    return () => {
      cancelled = true;
      if (reconnectTimer) clearTimeout(reconnectTimer);
      if (socket && (socket.readyState === WebSocket.OPEN || socket.readyState === WebSocket.CONNECTING)) {
        socket.close();
      }
    };
  }, [streamTickersKey]);

  const handleAddClick = () => {
    setEditingHolding(null);
    setModalOpen(true);
  };

  const handleEditClick = (holding: Holding) => {
    setEditingHolding(holding);
    setModalOpen(true);
  };

  const handleDeleteClick = async (id: number) => {
    if (!confirm("Are you sure you want to remove this holding?")) return;
    try {
      await deleteHolding(id);
      await loadPortfolio();
    } catch {
      alert("Failed to delete holding.");
    }
  };

  const handleQuickHoldingUpdate = async (id: number, data: HoldingUpdate) => {
    await updateHolding(id, data);
    await loadPortfolio();
  };

  const handleModalSubmit = async (data: HoldingCreate | HoldingUpdate, id?: number) => {
    if (id) {
      await updateHolding(id, data as HoldingUpdate);
    } else {
      await createHolding(data as HoldingCreate);
    }
    await loadPortfolio();
  };

  return (
    <div className="min-h-screen bg-background">
      {/* Header */}
      <header className="sticky top-0 z-40 border-b border-border bg-background/80 backdrop-blur-lg">
        <div className="mx-auto flex max-w-7xl items-center justify-between px-6 py-4">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-primary">
              <TrendingUp size={18} className="text-primary-foreground" />
            </div>
            <div>
              <h1 className="text-lg font-bold leading-tight">Portfolio Intelligence</h1>
              <p className="text-xs text-muted-foreground">Personal Dashboard</p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <button
              onClick={() => setCurrency(currency === "USD" ? "CAD" : "USD")}
              className="rounded-lg border border-border px-3 py-1.5 text-sm font-semibold transition-colors hover:bg-muted"
            >
              {currency}
            </button>
            <button
              onClick={loadPortfolio}
              className="rounded-lg border border-border p-2 text-muted-foreground transition-colors hover:bg-muted hover:text-foreground"
              aria-label="Refresh portfolio"
            >
              <RefreshCw size={16} className={loading ? "animate-spin" : ""} />
            </button>
            <button
              onClick={handleAddClick}
              className="flex items-center gap-1.5 rounded-lg bg-primary px-4 py-2 text-sm font-semibold text-primary-foreground transition-opacity hover:opacity-90"
            >
              <Plus size={16} />
              Add Holding
            </button>
          </div>
        </div>
      </header>

      {/* Main Content */}
      <main className="mx-auto max-w-7xl px-6 py-8 space-y-8">
        {error && (
          <div className="rounded-xl border border-destructive/30 bg-destructive/10 px-5 py-4 text-sm text-destructive">
            {error}
          </div>
        )}

        {loading && !portfolio ? (
          <div className="flex items-center justify-center py-24">
            <RefreshCw size={28} className="animate-spin text-muted-foreground" />
          </div>
        ) : portfolio ? (
          <div className="grid items-start gap-8 xl:grid-cols-[460px_minmax(0,1fr)] 2xl:grid-cols-[520px_minmax(0,1fr)]">
            <aside className="xl:sticky xl:top-24">
              <AIChatPanel />
            </aside>

            <div className="space-y-8">
              {/* AI Market Brief */}
              <div className="rounded-xl border border-border bg-card p-6">
                <div className="mb-3 flex items-center justify-between gap-3">
                  <h2 className="text-sm font-semibold uppercase tracking-wider text-muted-foreground">
                    AI Market Brief
                  </h2>
                  <button
                    onClick={loadMarketBrief}
                    className="inline-flex items-center gap-1 rounded-md border border-border px-2.5 py-1 text-xs text-muted-foreground transition-colors hover:bg-muted"
                  >
                    <RefreshCw size={12} className={marketBriefLoading ? "animate-spin" : ""} />
                    Refresh Brief
                  </button>
                </div>

                {marketBriefError && (
                  <div className="rounded-md border border-destructive/30 bg-destructive/10 px-3 py-2 text-xs text-destructive">
                    {marketBriefError}
                  </div>
                )}

                {!marketBriefError && marketBriefLoading && !marketBrief ? (
                  <div className="flex items-center gap-2 py-2 text-sm text-muted-foreground">
                    <RefreshCw size={14} className="animate-spin" />
                    Building AI summary...
                  </div>
                ) : (
                  <div className="space-y-2">
                    {(marketBrief || "No AI market brief available.").split(/\n{2,}/).filter(Boolean).map((paragraph, idx) => (
                      <p key={idx} className="text-sm leading-relaxed text-foreground/90 whitespace-pre-line">
                        {paragraph}
                      </p>
                    ))}
                  </div>
                )}

                {news.length > 0 && (
                  <div className="mt-4 border-t border-border pt-4">
                    <p className="mb-2 text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                      Top Headlines
                    </p>
                    <div className="space-y-1.5">
                      {news.slice(0, 5).map((article, i) => (
                        <a
                          key={`${article.url}-${i}`}
                          href={article.url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="block text-sm text-foreground hover:text-primary"
                        >
                          {article.title}
                        </a>
                      ))}
                    </div>
                  </div>
                )}

                <div className="mt-4 border-t border-border pt-4">
                  <p className="mb-2 text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                    Major Dates
                  </p>
                  {majorDates.length === 0 ? (
                    <p className="text-xs text-muted-foreground">No major macro dates available right now.</p>
                  ) : (
                    <div className="space-y-1.5">
                      {majorDates.slice(0, 6).map((event, idx) => (
                        <div key={`${event.event}-${event.date}-${idx}`} className="text-sm">
                          <span className="font-medium text-foreground">
                            {event.date ? new Date(event.date).toLocaleDateString("en-US", { month: "short", day: "numeric" }) : "TBD"}
                          </span>
                          <span className="text-muted-foreground"> · </span>
                          <span className="text-foreground/90">{event.event}</span>
                          {event.impact && (
                            <>
                              <span className="text-muted-foreground"> · </span>
                              <span className="text-muted-foreground">{event.impact}</span>
                            </>
                          )}
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </div>

              {/* Summary Cards */}
              <PortfolioSummaryCards
                totalValue={portfolio.total_value}
                totalCost={portfolio.total_cost}
                totalGainLoss={portfolio.total_gain_loss}
                totalGainLossPct={portfolio.total_gain_loss_pct}
                totalDailyGainLoss={portfolio.total_daily_gain_loss}
                totalDailyGainLossPct={portfolio.total_daily_gain_loss_pct}
                holdingsCount={portfolio.holdings.length}
                commodities={commodities}
              />

              {/* Allocations */}
              <div className="grid gap-8 lg:grid-cols-2">
                {/* Asset Allocation */}
                <div className="rounded-xl border border-border bg-card p-6">
                  <h2 className="mb-4 text-sm font-semibold uppercase tracking-wider text-muted-foreground">
                    Asset Allocation
                  </h2>
                  <AllocationChart holdings={portfolio.holdings} />
                </div>

                {/* Sector / Category Allocation */}
                <div className="rounded-xl border border-border bg-card p-6">
                  <h2 className="mb-4 text-sm font-semibold uppercase tracking-wider text-muted-foreground">
                    Sector / Category Allocation
                  </h2>
                  <SectorAllocationChart sectors={sectorAllocation} />
                </div>
              </div>

              {/* Holdings Table */}
              <div>
                <div className="mb-4 flex items-center justify-between">
                  <h2 className="text-sm font-semibold uppercase tracking-wider text-muted-foreground">
                    Holdings
                  </h2>
                  <div className="flex items-center gap-2">
                    <button
                      onClick={() => setBulkEditMode((prev) => !prev)}
                      className={`rounded-md border px-2.5 py-1 text-xs transition-colors ${
                        bulkEditMode
                          ? "border-primary/40 bg-primary/10 text-primary"
                          : "border-border text-muted-foreground hover:bg-muted"
                      }`}
                    >
                      {bulkEditMode ? "Done Editing" : "Edit Portfolio"}
                    </button>
                    <span className="text-xs text-muted-foreground">
                      {portfolio.holdings.length} position{portfolio.holdings.length !== 1 ? "s" : ""}
                    </span>
                  </div>
                </div>
                <HoldingsTable
                  holdings={portfolio.holdings}
                  onEdit={handleEditClick}
                  onDelete={handleDeleteClick}
                  bulkEditMode={bulkEditMode}
                  onQuickUpdate={handleQuickHoldingUpdate}
                />
              </div>

              {/* Phase 4 Risk Dashboard */}
              <RiskDashboard
                risk={risk}
                monteCarlo={monteCarlo}
                loading={riskLoading}
                error={riskError}
                onRefresh={loadRiskAnalytics}
                holdings={portfolio.holdings}
              />

              {/* News Feed */}
              <div>
                <h2 className="mb-4 text-sm font-semibold uppercase tracking-wider text-muted-foreground">
                  Trending Market News
                </h2>
                <NewsFeed news={news} />
              </div>
            </div>
          </div>
        ) : null}
      </main>

      {/* Modal */}
      <HoldingModal
        isOpen={modalOpen}
        editingHolding={editingHolding}
        onClose={() => setModalOpen(false)}
        onSubmit={handleModalSubmit}
      />
    </div>
  );
}
