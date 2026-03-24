"use client";

import { useState } from "react";
import { ChevronDown, ChevronUp } from "lucide-react";
import { PieChart, Pie, Cell, ResponsiveContainer, Tooltip } from "recharts";
import { useCurrency } from "@/components/CurrencyProvider";
import { SectorAllocationItem } from "@/lib/api";

interface SectorAllocationChartProps {
    sectors: SectorAllocationItem[] | null;
}

const COLORS = [
    "var(--chart-1)",
    "var(--chart-2)",
    "var(--chart-3)",
    "var(--chart-4)",
    "var(--chart-5)",
    "hsl(25, 95%, 53%)",
    "hsl(348, 83%, 47%)",
    "hsl(187, 72%, 43%)",
];

export default function SectorAllocationChart({ sectors }: SectorAllocationChartProps) {
    const { formatCurrency } = useCurrency();
    const [expandedSector, setExpandedSector] = useState<string | null>(null);

    if (!sectors || sectors.length === 0) {
        return <p className="py-10 text-center text-sm text-muted-foreground">No sector/category data available yet.</p>;
    }

    return (
        <div className="flex flex-col items-center gap-4">
            <ResponsiveContainer width="100%" height={280}>
                <PieChart>
                    <Pie
                        data={sectors}
                        cx="50%"
                        cy="50%"
                        innerRadius={68}
                        outerRadius={118}
                        paddingAngle={2}
                        dataKey="value"
                        nameKey="sector"
                        stroke="none"
                    >
                        {sectors.map((_, i) => (
                            <Cell key={`sector-cell-${i}`} fill={COLORS[i % COLORS.length]} />
                        ))}
                    </Pie>
                    <Tooltip
                        formatter={(value: number | string) => formatCurrency(Number(value))}
                        contentStyle={{
                            borderRadius: "0.75rem",
                            border: "1px solid var(--border)",
                            backgroundColor: "var(--card)",
                            fontSize: "0.85rem",
                        }}
                    />
                </PieChart>
            </ResponsiveContainer>

            <div className="w-full space-y-1.5">
                {sectors.map((item, i) => (
                    <div key={item.sector} className="rounded-md border border-transparent px-1 py-1 hover:border-border/60">
                        <button
                            onClick={() => setExpandedSector((prev) => (prev === item.sector ? null : item.sector))}
                            className="flex w-full items-center justify-between text-sm"
                        >
                            <span className="flex items-center gap-2">
                                <span
                                    className="inline-block h-3 w-3 rounded-full"
                                    style={{ backgroundColor: COLORS[i % COLORS.length] }}
                                />
                                <span className="font-medium">{item.sector}</span>
                                <span className="text-xs text-muted-foreground">({item.tickers.length})</span>
                            </span>
                            <span className="flex items-center gap-2">
                                <span className="font-mono text-muted-foreground">
                                    {(item.weight * 100).toFixed(1)}% · {formatCurrency(item.value)}
                                </span>
                                {expandedSector === item.sector ? (
                                    <ChevronUp size={14} className="text-muted-foreground" />
                                ) : (
                                    <ChevronDown size={14} className="text-muted-foreground" />
                                )}
                            </span>
                        </button>

                        {expandedSector === item.sector && (
                            <div className="mt-2 flex flex-wrap gap-1.5 pl-5">
                                {item.tickers.map((ticker) => (
                                    <span
                                        key={`${item.sector}-${ticker}`}
                                        className="rounded-md border border-border bg-muted/30 px-2 py-0.5 text-xs font-semibold tracking-wide"
                                    >
                                        {ticker}
                                    </span>
                                ))}
                            </div>
                        )}
                    </div>
                ))}
            </div>
        </div>
    );
}
