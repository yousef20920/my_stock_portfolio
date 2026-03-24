"use client";

import { useState, useEffect, useCallback } from "react";
import { useParams } from "next/navigation";
import Link from "next/link";
import { fetchStockDetail, fetchStockHistory, fetchStockNewsSummary, StockDetail, StockHistoryResponse } from "@/lib/api";
import KeyMetricsGrid from "@/components/KeyMetricsGrid";
import NewsFeed from "@/components/NewsFeed";
import FilingsList from "@/components/FilingsList";
import AISummaryWidget from "@/components/AISummaryWidget";
import StockPriceChart, { HistoryRange } from "@/components/StockPriceChart";
import {
    ArrowLeft,
    RefreshCw,
    TrendingUp,
    TrendingDown,
    Globe,
    Building2,
    Users,
    Calendar,
} from "lucide-react";
import { useCurrency } from "@/components/CurrencyProvider";

export default function StockDetailPage() {
    const params = useParams();
    const ticker = decodeURIComponent((params.ticker as string) || "").toUpperCase();

    const [data, setData] = useState<StockDetail | null>(null);
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState("");
    const [history, setHistory] = useState<StockHistoryResponse | null>(null);
    const [historyLoading, setHistoryLoading] = useState(true);
    const [historyError, setHistoryError] = useState("");
    const [historyRange, setHistoryRange] = useState<HistoryRange>("6mo");
    const [stockNewsBrief, setStockNewsBrief] = useState("");
    const [stockNewsBriefLoading, setStockNewsBriefLoading] = useState(false);
    const [stockNewsBriefError, setStockNewsBriefError] = useState("");

    const load = useCallback(async () => {
        if (!ticker) return;
        setLoading(true);
        setError("");
        try {
            const detail = await fetchStockDetail(ticker);
            setData(detail);
        } catch {
            setError("Could not load stock data. Make sure the backend is running.");
        } finally {
            setLoading(false);
        }
    }, [ticker]);

    const loadHistory = useCallback(async () => {
        if (!ticker) return;
        setHistoryLoading(true);
        setHistoryError("");
        try {
            const chart = await fetchStockHistory(ticker, historyRange, "1d");
            setHistory(chart);
        } catch {
            setHistoryError("Could not load timeline chart.");
        } finally {
            setHistoryLoading(false);
        }
    }, [ticker, historyRange]);

    const loadStockNewsBrief = useCallback(async () => {
        if (!ticker) return;
        setStockNewsBriefLoading(true);
        setStockNewsBriefError("");
        try {
            const text = await fetchStockNewsSummary(ticker);
            setStockNewsBrief(text || "");
        } catch {
            setStockNewsBriefError("Could not generate AI stock news brief.");
        } finally {
            setStockNewsBriefLoading(false);
        }
    }, [ticker]);

    useEffect(() => {
        load();
    }, [load]);

    useEffect(() => {
        loadHistory();
    }, [loadHistory]);

    useEffect(() => {
        loadStockNewsBrief();
    }, [loadStockNewsBrief]);

    const { currency, setCurrency, formatCurrency, convertValue } = useCurrency();
    const marketCap = data?.profile?.market_cap ?? data?.metrics?.market_cap ?? null;
    const fallbackNames: Record<string, string> = {
        "CL=F": "Crude Oil Futures",
        "GC=F": "Gold Futures",
        "SI=F": "Silver Futures",
        "^GSPC": "S&P 500 Index",
    };
    const displayName = data?.profile?.name || fallbackNames[ticker] || "No profile available";

    const formatLargeNumber = (val: number | null | undefined) => {
        if (val == null) return "—";
        const converted = convertValue(val) ?? val;
        const symbol = currency === "CAD" ? "C$" : "$";
        if (converted >= 1e12) return `${symbol}${(converted / 1e12).toFixed(2)}T`;
        if (converted >= 1e9) return `${symbol}${(converted / 1e9).toFixed(2)}B`;
        if (converted >= 1e6) return `${symbol}${(converted / 1e6).toFixed(2)}M`;
        return formatCurrency(val);
    };
    const formatSource = (source: string | null | undefined) => {
        if (!source) return "Unknown";
        if (source === "yahoo") return "Yahoo";
        if (source === "polygon") return "Polygon";
        if (source === "cache") return "Cache";
        return source;
    };

    return (
        <div className="min-h-screen bg-background">
            {/* Header */}
            <header className="sticky top-0 z-40 border-b border-border bg-background/80 backdrop-blur-lg">
                <div className="mx-auto flex max-w-7xl items-center justify-between px-6 py-4">
                    <div className="flex items-center gap-3">
                        <Link
                            href="/"
                            className="rounded-lg p-2 text-muted-foreground transition-colors hover:bg-muted hover:text-foreground"
                        >
                            <ArrowLeft size={18} />
                        </Link>
                        <div className="flex items-center gap-3">
                            {data?.profile?.image && (
                                <img
                                    src={data.profile.image}
                                    alt={ticker}
                                    className="h-8 w-8 rounded-lg"
                                    onError={(e) => { (e.target as HTMLImageElement).style.display = "none"; }}
                                />
                            )}
                            <div>
                                <h1 className="text-lg font-bold leading-tight">{ticker}</h1>
                                <p className="text-xs text-muted-foreground">
                                    {displayName}
                                </p>
                            </div>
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
                            onClick={() => {
                                load();
                                loadHistory();
                            }}
                            className="rounded-lg border border-border p-2 text-muted-foreground transition-colors hover:bg-muted hover:text-foreground"
                        >
                            <RefreshCw size={16} className={loading ? "animate-spin" : ""} />
                        </button>
                    </div>
                </div>
            </header>

            <main className="mx-auto max-w-7xl px-6 py-8 space-y-8">
                {error && (
                    <div className="rounded-xl border border-destructive/30 bg-destructive/10 px-5 py-4 text-sm text-destructive">
                        {error}
                    </div>
                )}

                {loading && !data ? (
                    <div className="flex items-center justify-center py-24">
                        <RefreshCw size={28} className="animate-spin text-muted-foreground" />
                    </div>
                ) : data ? (
                    <>
                        {/* Price Banner */}
                        <div className="rounded-xl border border-border bg-card p-6">
                            <div className="flex flex-wrap items-end gap-4">
                                <span className="text-4xl font-bold tracking-tight">
                                    {formatCurrency(data.quote?.price ?? data.profile?.price)}
                                </span>
                                {data.quote && (
                                    <div className="flex items-center gap-1.5 pb-1">
                                        {data.quote.change >= 0 ? (
                                            <TrendingUp size={18} className="text-emerald-500" />
                                        ) : (
                                            <TrendingDown size={18} className="text-red-500" />
                                        )}
                                        <span
                                            className={`text-lg font-semibold ${data.quote.change >= 0 ? "text-emerald-500" : "text-red-500"
                                                }`}
                                        >
                                            {data.quote.change >= 0 ? "+" : ""}
                                            {formatCurrency(data.quote.change)} ({data.quote.change_pct.toFixed(2)}%)
                                        </span>
                                    </div>
                                )}
                            </div>

                            {/* Quick stats row */}
                            {(data.quote || marketCap != null) && (
                                <div className="mt-4 flex flex-wrap gap-6 text-sm text-muted-foreground">
                                    {data.quote && (
                                        <>
                                            <span>Open: <span className="font-mono text-foreground">{formatCurrency(data.quote.open)}</span></span>
                                            <span>High: <span className="font-mono text-foreground">{formatCurrency(data.quote.high)}</span></span>
                                            <span>Low: <span className="font-mono text-foreground">{formatCurrency(data.quote.low)}</span></span>
                                            <span>Vol: <span className="font-mono text-foreground">{data.quote.volume?.toLocaleString()}</span></span>
                                            <span>VWAP: <span className="font-mono text-foreground">{formatCurrency(data.quote.vwap)}</span></span>
                                        </>
                                    )}
                                    {marketCap != null && (
                                        <span>Mkt Cap: <span className="font-mono text-foreground">{formatLargeNumber(marketCap)}</span></span>
                                    )}
                                    {data.quote?.source && (
                                        <span>Source: <span className="font-mono text-foreground">{formatSource(data.quote.source)}</span></span>
                                    )}
                                </div>
                            )}
                        </div>

                        {/* Price Timeline */}
                        <StockPriceChart
                            ticker={ticker}
                            points={history?.history ?? []}
                            range={historyRange}
                            onRangeChange={setHistoryRange}
                            loading={historyLoading}
                            error={historyError}
                        />

                        {/* AI Summary */}
                        <div className="w-full">
                            <AISummaryWidget type="stock" ticker={ticker} />
                        </div>

                        {/* AI Stock News Brief */}
                        <div className="rounded-xl border border-border bg-card p-6">
                            <div className="mb-3 flex items-center justify-between gap-3">
                                <h2 className="text-sm font-semibold uppercase tracking-wider text-muted-foreground">
                                    AI Stock News Brief
                                </h2>
                                <button
                                    onClick={loadStockNewsBrief}
                                    className="inline-flex items-center gap-1 rounded-md border border-border px-2.5 py-1 text-xs text-muted-foreground transition-colors hover:bg-muted"
                                >
                                    <RefreshCw size={12} className={stockNewsBriefLoading ? "animate-spin" : ""} />
                                    Refresh Brief
                                </button>
                            </div>
                            {stockNewsBriefError && (
                                <div className="rounded-md border border-destructive/30 bg-destructive/10 px-3 py-2 text-xs text-destructive">
                                    {stockNewsBriefError}
                                </div>
                            )}
                            {!stockNewsBriefError && stockNewsBriefLoading && !stockNewsBrief ? (
                                <div className="flex items-center gap-2 py-2 text-sm text-muted-foreground">
                                    <RefreshCw size={14} className="animate-spin" />
                                    Building AI summary...
                                </div>
                            ) : (
                                <div className="space-y-2">
                                    {(stockNewsBrief || "No AI stock brief available.").split(/\n{2,}/).filter(Boolean).map((paragraph, idx) => (
                                        <p key={idx} className="text-sm leading-relaxed text-foreground/90 whitespace-pre-line">
                                            {paragraph}
                                        </p>
                                    ))}
                                </div>
                            )}
                        </div>

                        {/* Company Info Bar */}
                        {(data.profile || marketCap != null) && (
                            <div className="flex flex-wrap gap-4 text-sm">
                                {data.profile?.sector && (
                                    <div className="flex items-center gap-1.5 rounded-lg border border-border bg-card px-3 py-2">
                                        <Building2 size={14} className="text-muted-foreground" />
                                        <span>{data.profile?.sector}</span>
                                        <span className="text-muted-foreground">·</span>
                                        <span className="text-muted-foreground">{data.profile?.industry}</span>
                                    </div>
                                )}
                                {marketCap != null && (
                                    <div className="rounded-lg border border-border bg-card px-3 py-2">
                                        Mkt Cap: <span className="font-semibold">{formatLargeNumber(marketCap)}</span>
                                    </div>
                                )}
                                {data.profile?.ceo && (
                                    <div className="flex items-center gap-1.5 rounded-lg border border-border bg-card px-3 py-2">
                                        <Users size={14} className="text-muted-foreground" />
                                        <span>{data.profile?.ceo}</span>
                                    </div>
                                )}
                                {data.profile?.ipo_date && (
                                    <div className="flex items-center gap-1.5 rounded-lg border border-border bg-card px-3 py-2">
                                        <Calendar size={14} className="text-muted-foreground" />
                                        <span>IPO {data.profile?.ipo_date}</span>
                                    </div>
                                )}
                                {data.profile?.website && (
                                    <a
                                        href={data.profile?.website}
                                        target="_blank"
                                        rel="noopener noreferrer"
                                        className="flex items-center gap-1.5 rounded-lg border border-border bg-card px-3 py-2 transition-colors hover:border-primary/30"
                                    >
                                        <Globe size={14} className="text-muted-foreground" />
                                        <span>Website</span>
                                    </a>
                                )}
                            </div>
                        )}

                        {/* About */}
                        {data.profile?.description && (
                            <div className="rounded-xl border border-border bg-card p-6">
                                <h2 className="mb-3 text-sm font-semibold uppercase tracking-wider text-muted-foreground">About</h2>
                                <p className="text-sm leading-relaxed text-muted-foreground line-clamp-4">
                                    {data.profile.description}
                                </p>
                            </div>
                        )}

                        {/* Key Metrics */}
                        <div>
                            <h2 className="mb-4 text-sm font-semibold uppercase tracking-wider text-muted-foreground">
                                Key Metrics (TTM)
                            </h2>
                            <KeyMetricsGrid metrics={data.metrics} />
                        </div>

                        {/* News + Filings side by side */}
                        <div className="grid gap-8 lg:grid-cols-2">
                            <div>
                                <h2 className="mb-4 text-sm font-semibold uppercase tracking-wider text-muted-foreground">
                                    Recent News
                                </h2>
                                <NewsFeed news={data.news} />
                            </div>

                            <div>
                                <h2 className="mb-4 text-sm font-semibold uppercase tracking-wider text-muted-foreground">
                                    SEC Filings
                                </h2>
                                <FilingsList filings={data.filings} />
                            </div>
                        </div>
                    </>
                ) : null}
            </main>
        </div>
    );
}
