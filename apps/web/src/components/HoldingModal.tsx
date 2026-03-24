"use client";

import { useState, useEffect } from "react";
import { Holding, HoldingCreate, HoldingUpdate } from "@/lib/api";
import { X } from "lucide-react";

interface HoldingModalProps {
    isOpen: boolean;
    editingHolding: Holding | null;
    onClose: () => void;
    onSubmit: (data: HoldingCreate | HoldingUpdate, id?: number) => Promise<void>;
}

export default function HoldingModal({ isOpen, editingHolding, onClose, onSubmit }: HoldingModalProps) {
    const [ticker, setTicker] = useState("");
    const [quantity, setQuantity] = useState("");
    const [avgCost, setAvgCost] = useState("");
    const [thesis, setThesis] = useState("");
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState("");

    const isEdit = !!editingHolding;

    useEffect(() => {
        if (editingHolding) {
            setTicker(editingHolding.ticker);
            setQuantity(String(editingHolding.quantity));
            setAvgCost(String(editingHolding.avg_cost));
            setThesis(editingHolding.thesis || "");
        } else {
            setTicker("");
            setQuantity("");
            setAvgCost("");
            setThesis("");
        }
        setError("");
    }, [editingHolding, isOpen]);

    if (!isOpen) return null;

    const handleSubmit = async (e: React.FormEvent) => {
        e.preventDefault();
        setError("");
        setLoading(true);

        try {
            if (isEdit) {
                const data: HoldingUpdate = {};
                if (quantity) data.quantity = parseFloat(quantity);
                if (avgCost) data.avg_cost = parseFloat(avgCost);
                if (thesis !== undefined) data.thesis = thesis;
                await onSubmit(data, editingHolding!.id);
            } else {
                if (!ticker || !quantity || !avgCost) {
                    setError("Ticker, shares, and avg cost are required.");
                    setLoading(false);
                    return;
                }
                const data: HoldingCreate = {
                    ticker: ticker.toUpperCase(),
                    quantity: parseFloat(quantity),
                    avg_cost: parseFloat(avgCost),
                    thesis: thesis || undefined,
                };
                await onSubmit(data);
            }
            onClose();
        } catch (err: unknown) {
            setError(err instanceof Error ? err.message : "Something went wrong.");
        } finally {
            setLoading(false);
        }
    };

    return (
        <div className="fixed inset-0 z-50 flex items-center justify-center">
            {/* Backdrop */}
            <div className="absolute inset-0 bg-black/40 backdrop-blur-sm" onClick={onClose} />

            {/* Modal */}
            <div className="relative z-10 w-full max-w-md rounded-2xl border border-border bg-card p-6 shadow-2xl animate-in fade-in zoom-in-95 duration-200">
                <div className="flex items-center justify-between mb-6">
                    <h2 className="text-xl font-bold">{isEdit ? "Edit Holding" : "Add Holding"}</h2>
                    <button onClick={onClose} className="rounded-lg p-1 hover:bg-muted transition-colors">
                        <X size={20} />
                    </button>
                </div>

                {error && (
                    <div className="mb-4 rounded-lg bg-destructive/10 px-4 py-2 text-sm text-destructive">
                        {error}
                    </div>
                )}

                <form onSubmit={handleSubmit} className="space-y-4">
                    <div>
                        <label className="block text-sm font-medium mb-1.5">Ticker</label>
                        <input
                            type="text"
                            value={ticker}
                            onChange={(e) => setTicker(e.target.value.toUpperCase())}
                            disabled={isEdit}
                            placeholder="e.g. AAPL"
                            className="w-full rounded-lg border border-input bg-background px-3 py-2 text-sm outline-none transition-colors focus:border-ring disabled:opacity-50 disabled:cursor-not-allowed"
                        />
                    </div>

                    <div className="grid grid-cols-2 gap-4">
                        <div>
                            <label className="block text-sm font-medium mb-1.5">Shares</label>
                            <input
                                type="number"
                                step="any"
                                value={quantity}
                                onChange={(e) => setQuantity(e.target.value)}
                                placeholder="10"
                                className="w-full rounded-lg border border-input bg-background px-3 py-2 text-sm outline-none transition-colors focus:border-ring"
                            />
                        </div>
                        <div>
                            <label className="block text-sm font-medium mb-1.5">Avg Cost ($)</label>
                            <input
                                type="number"
                                step="any"
                                value={avgCost}
                                onChange={(e) => setAvgCost(e.target.value)}
                                placeholder="175.50"
                                className="w-full rounded-lg border border-input bg-background px-3 py-2 text-sm outline-none transition-colors focus:border-ring"
                            />
                        </div>
                    </div>

                    <div>
                        <label className="block text-sm font-medium mb-1.5">Investment Thesis</label>
                        <textarea
                            value={thesis}
                            onChange={(e) => setThesis(e.target.value)}
                            placeholder="Why did you buy this stock?"
                            rows={3}
                            className="w-full rounded-lg border border-input bg-background px-3 py-2 text-sm outline-none transition-colors focus:border-ring resize-none"
                        />
                    </div>

                    <button
                        type="submit"
                        disabled={loading}
                        className="w-full rounded-lg bg-primary px-4 py-2.5 text-sm font-semibold text-primary-foreground transition-opacity hover:opacity-90 disabled:opacity-50"
                    >
                        {loading ? "Saving..." : isEdit ? "Save Changes" : "Add Holding"}
                    </button>
                </form>
            </div>
        </div>
    );
}
