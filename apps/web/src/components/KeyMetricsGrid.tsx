"use client";

import { KeyMetrics } from "@/lib/api";

interface KeyMetricsGridProps {
    metrics: KeyMetrics | null;
}

interface MetricItem {
    label: string;
    key: string;
    format: "number" | "pct" | "ratio" | "currency" | "large_currency";
}

export default function KeyMetricsGrid({ metrics }: KeyMetricsGridProps) {
    if (!metrics) {
        return (
            <p className="text-sm text-muted-foreground py-6 text-center">No metrics available.</p>
        );
    }

    const items: MetricItem[] = [
        { label: "P/E Ratio", key: "pe_ratio", format: "ratio" },
        { label: "ROE", key: "roe", format: "pct" },
        { label: "EV/EBITDA", key: "ev_to_ebitda", format: "ratio" },
        { label: "EV/FCF", key: "ev_to_fcf", format: "ratio" },
        { label: "Current Ratio", key: "current_ratio", format: "ratio" },
        { label: "Debt/EBITDA", key: "debt_to_equity", format: "ratio" },
        { label: "EV/Sales", key: "price_to_sales", format: "ratio" },
        { label: "FCF Yield", key: "dividend_yield", format: "pct" },
        { label: "Return on Assets", key: "return_on_assets", format: "pct" },
        { label: "Return on Capital", key: "return_on_capital", format: "pct" },
        { label: "Capex/Revenue", key: "capex_to_revenue", format: "pct" },
        { label: "Operating Cycle", key: "operating_cycle", format: "number" },
    ];

    const format = (item: MetricItem): string => {
        const val = (metrics as unknown as Record<string, number | null | undefined>)[item.key];
        if (val == null) return "—";
        switch (item.format) {
            case "pct":
                return `${(val * 100).toFixed(2)}%`;
            case "ratio":
                return val.toFixed(2);
            case "number":
                return val.toFixed(1);
            case "currency":
                return `$${val.toFixed(2)}`;
            case "large_currency":
                if (val >= 1e12) return `$${(val / 1e12).toFixed(2)}T`;
                if (val >= 1e9) return `$${(val / 1e9).toFixed(2)}B`;
                return `$${(val / 1e6).toFixed(0)}M`;
            default:
                return String(val);
        }
    };

    return (
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4">
            {items.map((item) => {
                const val = (metrics as unknown as Record<string, number | null | undefined>)[item.key];
                return (
                    <div
                        key={item.label}
                        className="rounded-lg border border-border bg-muted/30 px-3 py-2.5"
                    >
                        <p className="text-[11px] font-medium uppercase tracking-wider text-muted-foreground">
                            {item.label}
                        </p>
                        <p className={`mt-0.5 truncate text-lg font-bold tracking-tight ${val == null ? "text-muted-foreground" : ""}`} title={format(item)}>
                            {format(item)}
                        </p>
                    </div>
                );
            })}
        </div>
    );
}
