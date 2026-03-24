"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Holding, HoldingUpdate } from "@/lib/api";
import { Trash2, Pencil, TrendingUp, TrendingDown, ArrowUpDown, ArrowUp, ArrowDown } from "lucide-react";
import { useCurrency } from "@/components/CurrencyProvider";

interface HoldingsTableProps {
    holdings: Holding[];
    onEdit: (holding: Holding) => void;
    onDelete: (id: number) => void;
    bulkEditMode?: boolean;
    onQuickUpdate?: (id: number, data: HoldingUpdate) => Promise<void>;
}

type SortKey =
    | "ticker"
    | "quantity"
    | "avg_cost"
    | "current_price"
    | "market_value"
    | "daily_gain_loss"
    | "gain_loss";

type SortDirection = "asc" | "desc";

export default function HoldingsTable({
    holdings,
    onEdit,
    onDelete,
    bulkEditMode = false,
    onQuickUpdate,
}: HoldingsTableProps) {
    const { formatCurrency } = useCurrency();
    const router = useRouter();
    const [sortKey, setSortKey] = useState<SortKey>("ticker");
    const [sortDirection, setSortDirection] = useState<SortDirection>("asc");
    const [draftRows, setDraftRows] = useState<Record<number, { quantity: string; avgCost: string }>>({});
    const [savingRowId, setSavingRowId] = useState<number | null>(null);
    const [rowError, setRowError] = useState("");

    const formatPct = (val: number | null | undefined) =>
        val != null ? `${val >= 0 ? "+" : ""}${val.toFixed(2)}%` : "—";
    const formatSource = (source: string | null | undefined) => {
        if (!source) return "Unknown";
        if (source === "yahoo") return "Yahoo";
        if (source === "polygon") return "Polygon";
        if (source === "cache") return "Cache";
        return source;
    };

    const toggleSort = (key: SortKey) => {
        if (sortKey === key) {
            setSortDirection((prev) => (prev === "asc" ? "desc" : "asc"));
            return;
        }
        setSortKey(key);
        setSortDirection("asc");
    };

    const getSortIcon = (key: SortKey) => {
        if (sortKey !== key) return <ArrowUpDown size={13} className="text-muted-foreground/70" />;
        if (sortDirection === "asc") return <ArrowUp size={13} className="text-primary" />;
        return <ArrowDown size={13} className="text-primary" />;
    };

    const compareNullableNumbers = (a: number | null | undefined, b: number | null | undefined) => {
        const aMissing = a == null;
        const bMissing = b == null;
        if (aMissing && bMissing) return 0;
        if (aMissing) return 1;
        if (bMissing) return -1;
        return a - b;
    };

    const sortedHoldings = useMemo(() => {
        const rows = [...holdings];
        rows.sort((a, b) => {
            let cmp = 0;

            switch (sortKey) {
                case "ticker":
                    cmp = a.ticker.localeCompare(b.ticker);
                    break;
                case "quantity":
                    cmp = a.quantity - b.quantity;
                    break;
                case "avg_cost":
                    cmp = a.avg_cost - b.avg_cost;
                    break;
                case "current_price":
                    cmp = compareNullableNumbers(a.current_price, b.current_price);
                    break;
                case "market_value":
                    cmp = compareNullableNumbers(
                        a.market_value ?? a.cost_basis ?? (a.quantity * a.avg_cost),
                        b.market_value ?? b.cost_basis ?? (b.quantity * b.avg_cost),
                    );
                    break;
                case "daily_gain_loss":
                    cmp = compareNullableNumbers(a.daily_gain_loss, b.daily_gain_loss);
                    break;
                case "gain_loss":
                    cmp = compareNullableNumbers(a.gain_loss, b.gain_loss);
                    break;
                default:
                    cmp = 0;
            }

            return sortDirection === "asc" ? cmp : -cmp;
        });

        return rows;
    }, [holdings, sortKey, sortDirection]);

    useEffect(() => {
        if (!bulkEditMode) {
            setRowError("");
            return;
        }
        const nextDrafts: Record<number, { quantity: string; avgCost: string }> = {};
        for (const holding of holdings) {
            nextDrafts[holding.id] = {
                quantity: String(holding.quantity),
                avgCost: String(holding.avg_cost),
            };
        }
        setDraftRows(nextDrafts);
        setRowError("");
    }, [bulkEditMode, holdings]);

    const updateDraft = (id: number, field: "quantity" | "avgCost", value: string) => {
        setDraftRows((prev) => ({
            ...prev,
            [id]: {
                quantity: prev[id]?.quantity ?? "",
                avgCost: prev[id]?.avgCost ?? "",
                [field]: value,
            },
        }));
    };

    const saveRow = async (holding: Holding) => {
        if (!onQuickUpdate) return;
        const draft = draftRows[holding.id];
        if (!draft) return;

        const nextQuantity = Number(draft.quantity);
        const nextAvgCost = Number(draft.avgCost);

        if (!Number.isFinite(nextQuantity) || nextQuantity <= 0 || !Number.isFinite(nextAvgCost) || nextAvgCost <= 0) {
            setRowError(`Invalid values for ${holding.ticker}. Shares and Avg Cost must be positive.`);
            return;
        }

        setSavingRowId(holding.id);
        setRowError("");
        try {
            await onQuickUpdate(holding.id, {
                quantity: nextQuantity,
                avg_cost: nextAvgCost,
            });
        } catch (err: unknown) {
            const message = err instanceof Error ? err.message : "Failed to update holding.";
            setRowError(message);
        } finally {
            setSavingRowId(null);
        }
    };

    if (holdings.length === 0) {
        return (
            <div className="flex flex-col items-center justify-center py-16 text-muted-foreground">
                <svg width="64" height="64" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1" className="mb-4 opacity-40">
                    <path d="M21 12V7H5a2 2 0 0 1 0-4h14v4" />
                    <path d="M3 5v14a2 2 0 0 0 2 2h16v-5" />
                    <path d="M18 12a2 2 0 0 0 0 4h4v-4Z" />
                </svg>
                <p className="text-lg font-medium">No holdings yet</p>
                <p className="text-sm">Add your first stock to get started.</p>
            </div>
        );
    }

    return (
        <div className="overflow-x-auto rounded-xl border border-border">
            {bulkEditMode && (
                <div className="border-b border-border bg-primary/5 px-4 py-2 text-xs text-muted-foreground">
                    Inline edit mode: update Shares and Avg Cost directly, then click <span className="font-semibold text-foreground">Save</span> on each row.
                </div>
            )}
            {rowError && (
                <div className="border-b border-destructive/30 bg-destructive/10 px-4 py-2 text-xs text-destructive">
                    {rowError}
                </div>
            )}
            <table className="w-full text-sm">
                <thead>
                    <tr className="border-b border-border bg-muted/50">
                        <th className="px-4 py-3 text-left whitespace-nowrap font-semibold">
                            <button onClick={() => toggleSort("ticker")} className="inline-flex items-center gap-1">
                                Ticker
                                {getSortIcon("ticker")}
                            </button>
                        </th>
                        <th className="px-4 py-3 text-right whitespace-nowrap font-semibold">
                            <button onClick={() => toggleSort("quantity")} className="inline-flex items-center gap-1">
                                Shares
                                {getSortIcon("quantity")}
                            </button>
                        </th>
                        <th className="px-4 py-3 text-right whitespace-nowrap font-semibold">
                            <button onClick={() => toggleSort("avg_cost")} className="inline-flex items-center gap-1">
                                Avg Cost
                                {getSortIcon("avg_cost")}
                            </button>
                        </th>
                        <th className="px-4 py-3 text-right whitespace-nowrap font-semibold">
                            <button onClick={() => toggleSort("current_price")} className="inline-flex items-center gap-1">
                                Price
                                {getSortIcon("current_price")}
                            </button>
                        </th>
                        <th className="px-4 py-3 text-right whitespace-nowrap font-semibold">
                            <button onClick={() => toggleSort("market_value")} className="inline-flex items-center gap-1">
                                Market Value
                                {getSortIcon("market_value")}
                            </button>
                        </th>
                        <th className="px-4 py-3 text-right whitespace-nowrap font-semibold">
                            <button onClick={() => toggleSort("daily_gain_loss")} className="inline-flex items-center gap-1">
                                1D Return
                                {getSortIcon("daily_gain_loss")}
                            </button>
                        </th>
                        <th className="px-4 py-3 text-right whitespace-nowrap font-semibold">
                            <button onClick={() => toggleSort("gain_loss")} className="inline-flex items-center gap-1">
                                Total Return
                                {getSortIcon("gain_loss")}
                            </button>
                        </th>
                        <th className="px-4 py-3 text-center whitespace-nowrap font-semibold">Actions</th>
                    </tr>
                </thead>
                <tbody>
                    {sortedHoldings.map((h) => {
                        const isPositive = h.gain_loss != null && h.gain_loss >= 0;
                        const hasMarketData = h.current_price != null;
                        const stockHref = `/stock/${encodeURIComponent(h.ticker)}`;
                        const draft = draftRows[h.id];

                        return (
                            <tr
                                key={h.id}
                                className={`border-b border-border last:border-0 transition-colors ${bulkEditMode ? "hover:bg-muted/20" : "cursor-pointer hover:bg-muted/30"}`}
                                onClick={bulkEditMode ? undefined : () => router.push(stockHref)}
                                onKeyDown={(e) => {
                                    if (bulkEditMode) return;
                                    if (e.key === "Enter" || e.key === " ") {
                                        e.preventDefault();
                                        router.push(stockHref);
                                    }
                                }}
                                role={bulkEditMode ? undefined : "button"}
                                tabIndex={bulkEditMode ? -1 : 0}
                            >
                                <td className="px-4 py-3 whitespace-nowrap">
                                    {bulkEditMode ? (
                                        <span className="font-bold tracking-wide text-primary">{h.ticker}</span>
                                    ) : (
                                        <Link
                                            href={stockHref}
                                            onClick={(e) => e.stopPropagation()}
                                            className="font-bold tracking-wide text-primary hover:underline"
                                        >
                                            {h.ticker}
                                        </Link>
                                    )}
                                </td>
                                {bulkEditMode ? (
                                    <>
                                        <td className="px-4 py-3 text-right whitespace-nowrap font-mono">
                                            <input
                                                type="number"
                                                step="any"
                                                value={draft?.quantity ?? String(h.quantity)}
                                                onChange={(e) => updateDraft(h.id, "quantity", e.target.value)}
                                                onClick={(e) => e.stopPropagation()}
                                                className="w-24 rounded border border-border bg-background px-2 py-1 text-right text-xs"
                                            />
                                        </td>
                                        <td className="px-4 py-3 text-right whitespace-nowrap font-mono">
                                            <input
                                                type="number"
                                                step="any"
                                                value={draft?.avgCost ?? String(h.avg_cost)}
                                                onChange={(e) => updateDraft(h.id, "avgCost", e.target.value)}
                                                onClick={(e) => e.stopPropagation()}
                                                className="w-24 rounded border border-border bg-background px-2 py-1 text-right text-xs"
                                            />
                                        </td>
                                    </>
                                ) : (
                                    <>
                                        <td className="px-4 py-3 text-right whitespace-nowrap font-mono">{h.quantity}</td>
                                        <td className="px-4 py-3 text-right whitespace-nowrap font-mono">{formatCurrency(h.avg_cost)}</td>
                                    </>
                                )}
                                <td className="px-4 py-3 text-right whitespace-nowrap font-mono">
                                    {hasMarketData ? (
                                        <div className="flex flex-col items-end">
                                            <span>{formatCurrency(h.current_price)}</span>
                                            <span className="text-[10px] uppercase tracking-wide text-muted-foreground">
                                                {formatSource(h.market_source)}
                                            </span>
                                        </div>
                                    ) : (
                                        <span className="text-muted-foreground text-xs">No data</span>
                                    )}
                                </td>
                                <td className="px-4 py-3 text-right whitespace-nowrap font-mono">
                                    {hasMarketData ? formatCurrency(h.market_value) : formatCurrency(h.cost_basis)}
                                </td>
                                <td className="px-4 py-3 text-right whitespace-nowrap">
                                    {hasMarketData && h.daily_gain_loss != null ? (
                                        <div className="flex flex-col items-end">
                                            <span className={`font-mono font-medium ${h.daily_gain_loss >= 0 ? "text-emerald-500" : "text-red-500"}`}>
                                                {h.daily_gain_loss >= 0 && h.daily_gain_loss !== 0 ? "+" : ""}{formatCurrency(h.daily_gain_loss)}
                                            </span>
                                            <span className={`text-xs ${h.daily_gain_loss >= 0 ? "text-emerald-500/70" : "text-red-500/70"}`}>
                                                {formatPct(h.daily_gain_loss_pct)}
                                            </span>
                                        </div>
                                    ) : (
                                        <span className="text-muted-foreground text-xs">—</span>
                                    )}
                                </td>
                                <td className="px-4 py-3 text-right whitespace-nowrap">
                                    {hasMarketData ? (
                                        <div className="flex items-center justify-end gap-1">
                                            {isPositive ? (
                                                <TrendingUp size={14} className="text-emerald-500" />
                                            ) : (
                                                <TrendingDown size={14} className="text-red-500" />
                                            )}
                                            <div className="flex flex-col items-end">
                                                <span className={`font-mono font-medium ${isPositive ? "text-emerald-500" : "text-red-500"}`}>
                                                    {formatCurrency(h.gain_loss)}
                                                </span>
                                                <span className={`text-xs ${isPositive ? "text-emerald-500/70" : "text-red-500/70"}`}>
                                                    {formatPct(h.gain_loss_pct)}
                                                </span>
                                            </div>
                                        </div>
                                    ) : (
                                        <span className="text-muted-foreground text-xs">—</span>
                                    )}
                                </td>
                                <td className="px-4 py-3 text-center whitespace-nowrap">
                                    <div className="flex items-center justify-center gap-2">
                                        {bulkEditMode ? (
                                            <button
                                                onClick={(e) => {
                                                    e.stopPropagation();
                                                    saveRow(h);
                                                }}
                                                disabled={savingRowId === h.id}
                                                className="rounded-md border border-border px-2 py-1 text-xs text-muted-foreground hover:bg-muted disabled:opacity-60"
                                            >
                                                {savingRowId === h.id ? "Saving..." : "Save"}
                                            </button>
                                        ) : (
                                            <>
                                                <button
                                                    onClick={(e) => {
                                                        e.stopPropagation();
                                                        onEdit(h);
                                                    }}
                                                    className="rounded-lg p-1.5 text-muted-foreground transition-colors hover:bg-accent hover:text-foreground"
                                                    aria-label={`Edit ${h.ticker}`}
                                                >
                                                    <Pencil size={16} />
                                                </button>
                                                <button
                                                    onClick={(e) => {
                                                        e.stopPropagation();
                                                        onDelete(h.id);
                                                    }}
                                                    className="rounded-lg p-1.5 text-muted-foreground transition-colors hover:bg-destructive/10 hover:text-destructive"
                                                    aria-label={`Delete ${h.ticker}`}
                                                >
                                                    <Trash2 size={16} />
                                                </button>
                                            </>
                                        )}
                                    </div>
                                </td>
                            </tr>
                        );
                    })}
                </tbody>
            </table>
        </div>
    );
}
