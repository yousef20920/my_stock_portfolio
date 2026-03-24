"use client";

import { useMemo } from "react";
import { LineChart, Line, XAxis, YAxis, Tooltip, CartesianGrid, ResponsiveContainer } from "recharts";
import { RefreshCw, ExternalLink } from "lucide-react";
import { StockHistoryPoint } from "@/lib/api";
import { useCurrency } from "@/components/CurrencyProvider";

export type HistoryRange = "1mo" | "3mo" | "6mo" | "1y" | "5y" | "max";

interface StockPriceChartProps {
    ticker: string;
    points: StockHistoryPoint[];
    range: HistoryRange;
    onRangeChange: (range: HistoryRange) => void;
    loading: boolean;
    error: string;
}

const RANGE_OPTIONS: Array<{ label: string; value: HistoryRange }> = [
    { label: "1M", value: "1mo" },
    { label: "3M", value: "3mo" },
    { label: "6M", value: "6mo" },
    { label: "1Y", value: "1y" },
    { label: "5Y", value: "5y" },
    { label: "MAX", value: "max" },
];

export default function StockPriceChart({
    ticker,
    points,
    range,
    onRangeChange,
    loading,
    error,
}: StockPriceChartProps) {
    const { formatCurrency } = useCurrency();

    const chartData = useMemo(() => {
        return points.map((point) => {
            const date = new Date(point.date);
            const label =
                range === "1mo" || range === "3mo" || range === "6mo"
                    ? date.toLocaleDateString("en-US", { month: "short", day: "numeric" })
                    : date.toLocaleDateString("en-US", { month: "short", year: "2-digit" });

            return {
                ...point,
                label,
            };
        });
    }, [points, range]);

    return (
        <div className="rounded-xl border border-border bg-card p-6">
            <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
                <h2 className="text-sm font-semibold uppercase tracking-wider text-muted-foreground">
                    Price Timeline
                </h2>
                <div className="flex items-center gap-3">
                    {RANGE_OPTIONS.map((option) => (
                        <button
                            key={option.value}
                            onClick={() => onRangeChange(option.value)}
                            className={`rounded-md border px-2.5 py-1 text-xs font-semibold transition-colors ${range === option.value
                                ? "border-primary bg-primary text-primary-foreground"
                                : "border-border text-muted-foreground hover:bg-muted hover:text-foreground"
                                }`}
                        >
                            {option.label}
                        </button>
                    ))}
                    <a
                        href={`https://finance.yahoo.com/quote/${ticker}/chart`}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-flex items-center gap-1 rounded-md border border-border px-2.5 py-1 text-xs font-semibold text-muted-foreground transition-colors hover:bg-muted hover:text-foreground"
                    >
                        Yahoo
                        <ExternalLink size={12} />
                    </a>
                </div>
            </div>

            {loading ? (
                <div className="flex h-[300px] items-center justify-center text-muted-foreground">
                    <RefreshCw size={20} className="animate-spin" />
                </div>
            ) : error ? (
                <div className="flex h-[300px] flex-col items-center justify-center gap-3 text-sm text-muted-foreground">
                    <p>{error}</p>
                    <a
                        href={`https://finance.yahoo.com/quote/${ticker}/chart`}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-flex items-center gap-1.5 rounded-md border border-border px-3 py-1.5 text-xs font-semibold transition-colors hover:bg-muted"
                    >
                        Open Full Chart
                        <ExternalLink size={14} />
                    </a>
                </div>
            ) : chartData.length === 0 ? (
                <div className="flex h-[300px] flex-col items-center justify-center gap-3 text-sm text-muted-foreground">
                    <p>No historical data available.</p>
                    <a
                        href={`https://finance.yahoo.com/quote/${ticker}/chart`}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-flex items-center gap-1.5 rounded-md border border-border px-3 py-1.5 text-xs font-semibold transition-colors hover:bg-muted"
                    >
                        Open Full Chart
                        <ExternalLink size={14} />
                    </a>
                </div>
            ) : (
                <ResponsiveContainer width="100%" height={300}>
                    <LineChart data={chartData} margin={{ top: 8, right: 8, left: 8, bottom: 8 }}>
                        <CartesianGrid strokeDasharray="2 2" vertical={false} stroke="var(--border)" />
                        <XAxis
                            dataKey="label"
                            minTickGap={28}
                            tick={{ fontSize: 12, fill: "var(--foreground)" }}
                            axisLine={false}
                            tickLine={false}
                            tickMargin={10}
                        />
                        <YAxis
                            tickFormatter={(val: number) => formatCurrency(val)}
                            width={95}
                            tick={{ fontSize: 12, fill: "var(--foreground)" }}
                            axisLine={false}
                            tickLine={false}
                            domain={["dataMin", "dataMax"]}
                            tickMargin={10}
                        />
                        <Tooltip
                            formatter={(value: number | string) => formatCurrency(Number(value))}
                            labelFormatter={(_, payload) => {
                                const point = payload?.[0]?.payload as { date?: string } | undefined;
                                if (!point?.date) return "";
                                return new Date(point.date).toLocaleDateString("en-US", {
                                    year: "numeric",
                                    month: "short",
                                    day: "numeric",
                                });
                            }}
                            contentStyle={{
                                backgroundColor: "var(--card)",
                                color: "var(--foreground)",
                                borderRadius: "0.75rem",
                                border: "1px solid var(--border)",
                                boxShadow: "0 4px 12px rgba(0,0,0,.08)",
                                fontSize: "0.85rem",
                            }}
                        />
                        <Line
                            type="monotone"
                            dataKey="close"
                            stroke="var(--chart-2)"
                            strokeWidth={3}
                            dot={false}
                            activeDot={{
                                r: 5,
                                fill: "var(--background)",
                                stroke: "var(--chart-2)",
                                strokeWidth: 2,
                            }}
                        />
                    </LineChart>
                </ResponsiveContainer>
            )}
        </div>
    );
}
