"use client";

import Link from "next/link";
import { useCurrency } from "@/components/CurrencyProvider";
import { CommoditiesResponse } from "@/lib/api";

interface PortfolioSummaryCardsProps {
    totalValue: number;
    totalCost: number;
    totalGainLoss: number;
    totalGainLossPct: number;
    totalDailyGainLoss: number;
    totalDailyGainLossPct: number;
    holdingsCount: number;
    commodities?: CommoditiesResponse | null;
}

export default function PortfolioSummaryCards({
    totalValue,
    totalCost,
    totalGainLoss,
    totalGainLossPct,
    totalDailyGainLoss,
    totalDailyGainLossPct,
    holdingsCount,
    commodities,
}: PortfolioSummaryCardsProps) {
    const { formatCurrency } = useCurrency();
    const formatSource = (source?: string | null) => {
        if (!source) return null;
        if (source === "yahoo") return "Yahoo";
        if (source === "polygon") return "Polygon";
        if (source === "cache") return "Cache";
        return source;
    };

    const cards = [
        {
            label: "Total Value",
            value: formatCurrency(totalValue),
            sub: null,
        },
        {
            label: "Total Cost",
            value: formatCurrency(totalCost),
            sub: null,
        },
        {
            label: "All-Time Return",
            value: `${totalGainLoss >= 0 ? "+" : ""}${formatCurrency(totalGainLoss)}`,
            sub: `${totalGainLoss >= 0 ? "+" : ""}${totalGainLossPct.toFixed(2)}%`,
            color: totalGainLoss >= 0 ? "text-emerald-500" : "text-red-500",
        },
        {
            label: "Daily Return",
            value: `${totalDailyGainLoss >= 0 ? "+" : ""}${formatCurrency(totalDailyGainLoss)}`,
            sub: `${totalDailyGainLoss >= 0 ? "+" : ""}${totalDailyGainLossPct.toFixed(2)}%`,
            color: totalDailyGainLoss >= 0 ? "text-emerald-500" : "text-red-500",
        },
        {
            label: "Holdings",
            value: String(holdingsCount),
            sub: holdingsCount === 1 ? "stock" : "stocks",
        },
        {
            label: "Oil",
            value: commodities?.oil?.price != null ? formatCurrency(commodities.oil.price) : "—",
            sub: commodities?.oil?.change_pct != null
                ? `${commodities.oil.change_pct >= 0 ? "+" : ""}${commodities.oil.change_pct.toFixed(2)}%`
                : "No data",
            source: formatSource(commodities?.oil?.source),
            color:
                commodities?.oil?.change_pct != null
                    ? commodities.oil.change_pct >= 0
                        ? "text-emerald-500"
                        : "text-red-500"
                    : "",
            href: `/stock/${encodeURIComponent("CL=F")}`,
        },
        {
            label: "Gold",
            value: commodities?.gold?.price != null ? formatCurrency(commodities.gold.price) : "—",
            sub: commodities?.gold?.change_pct != null
                ? `${commodities.gold.change_pct >= 0 ? "+" : ""}${commodities.gold.change_pct.toFixed(2)}%`
                : "No data",
            source: formatSource(commodities?.gold?.source),
            color:
                commodities?.gold?.change_pct != null
                    ? commodities.gold.change_pct >= 0
                        ? "text-emerald-500"
                        : "text-red-500"
                    : "",
            href: `/stock/${encodeURIComponent("GC=F")}`,
        },
        {
            label: "Silver",
            value: commodities?.silver?.price != null ? formatCurrency(commodities.silver.price) : "—",
            sub: commodities?.silver?.change_pct != null
                ? `${commodities.silver.change_pct >= 0 ? "+" : ""}${commodities.silver.change_pct.toFixed(2)}%`
                : "No data",
            source: formatSource(commodities?.silver?.source),
            color:
                commodities?.silver?.change_pct != null
                    ? commodities.silver.change_pct >= 0
                        ? "text-emerald-500"
                        : "text-red-500"
                    : "",
            href: `/stock/${encodeURIComponent("SI=F")}`,
        },
        {
            label: "S&P 500",
            value: commodities?.sp500?.price != null ? formatCurrency(commodities.sp500.price) : "—",
            sub: commodities?.sp500?.change_pct != null
                ? `${commodities.sp500.change_pct >= 0 ? "+" : ""}${commodities.sp500.change_pct.toFixed(2)}%`
                : "No data",
            source: formatSource(commodities?.sp500?.source),
            color:
                commodities?.sp500?.change_pct != null
                    ? commodities.sp500.change_pct >= 0
                        ? "text-emerald-500"
                        : "text-red-500"
                    : "",
            href: `/stock/${encodeURIComponent("^GSPC")}`,
        },
    ];

    return (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-4">
            {cards.map((card) => (
                card.href ? (
                    <Link
                        key={card.label}
                        href={card.href}
                        className="rounded-xl border border-border bg-card p-4 transition-shadow hover:shadow-md hover:border-primary/30"
                    >
                        <p className="text-xs font-medium uppercase tracking-wider text-muted-foreground mb-1">
                            {card.label}
                        </p>
                        <p className={`truncate text-xl font-bold tracking-tight lg:text-2xl ${card.color || ""}`} title={card.value}>
                            {card.value}
                        </p>
                        {card.sub && (
                            <p className={`text-sm mt-0.5 ${card.color || "text-muted-foreground"}`}>
                                {card.sub}
                            </p>
                        )}
                        {card.source && (
                            <p className="mt-0.5 text-[11px] uppercase tracking-wide text-muted-foreground">
                                Source: {card.source}
                            </p>
                        )}
                    </Link>
                ) : (
                    <div
                        key={card.label}
                        className="rounded-xl border border-border bg-card p-4 transition-shadow hover:shadow-md"
                    >
                        <p className="text-xs font-medium uppercase tracking-wider text-muted-foreground mb-1">
                            {card.label}
                        </p>
                        <p className={`truncate text-xl font-bold tracking-tight lg:text-2xl ${card.color || ""}`} title={card.value}>
                            {card.value}
                        </p>
                        {card.sub && (
                            <p className={`text-sm mt-0.5 ${card.color || "text-muted-foreground"}`}>
                                {card.sub}
                            </p>
                        )}
                        {card.source && (
                            <p className="mt-0.5 text-[11px] uppercase tracking-wide text-muted-foreground">
                                Source: {card.source}
                            </p>
                        )}
                    </div>
                )
            ))}
        </div>
    );
}
