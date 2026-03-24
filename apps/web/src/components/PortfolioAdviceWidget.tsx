"use client";

import { useState } from "react";
import { Sparkles, Loader2 } from "lucide-react";
import { fetchPortfolioAdvice } from "@/lib/api";

export default function PortfolioAdviceWidget() {
    const [advice, setAdvice] = useState<string | null>(null);
    const [isLoading, setIsLoading] = useState(false);
    const [error, setError] = useState<string | null>(null);

    const loadAdvice = async () => {
        setIsLoading(true);
        setError(null);
        try {
            const text = await fetchPortfolioAdvice();
            setAdvice(text);
        } catch {
            setError("Failed to generate portfolio improvement advice.");
        } finally {
            setIsLoading(false);
        }
    };

    return (
        <div className="rounded-2xl border border-emerald-500/25 bg-gradient-to-br from-emerald-500/10 via-card to-card p-5 shadow-sm relative overflow-hidden">
            <div className="absolute top-0 right-0 p-4 opacity-10">
                <Sparkles size={120} />
            </div>

            <div className="relative z-10 flex items-center justify-between">
                <div className="flex items-center gap-2 text-emerald-600 dark:text-emerald-400">
                    <Sparkles size={18} />
                    <h2 className="text-sm font-bold uppercase tracking-wider">AI Rebalance Advisor</h2>
                </div>

                {!advice && !isLoading && (
                    <button
                        onClick={loadAdvice}
                        className="rounded-full bg-emerald-500/15 px-3 py-1.5 text-xs font-semibold text-emerald-700 transition-colors hover:bg-emerald-500/25 dark:text-emerald-300"
                    >
                        Generate Plan
                    </button>
                )}
            </div>

            <div className="relative z-10 mt-4 min-h-[80px]">
                {isLoading ? (
                    <div className="flex h-[80px] items-center gap-3 text-muted-foreground">
                        <Loader2 size={16} className="animate-spin" />
                        <span className="text-sm">Building your diversification and rebalancing plan...</span>
                    </div>
                ) : error ? (
                    <div className="text-sm text-red-500">{error}</div>
                ) : advice ? (
                    <div className="rounded-lg border border-border/70 bg-background/70 p-4">
                        <pre className="whitespace-pre-wrap break-words text-sm leading-relaxed text-zinc-900 dark:text-zinc-100 font-sans">
                            {advice}
                        </pre>
                    </div>
                ) : (
                    <p className="text-sm text-muted-foreground">
                        Get an AI plan for diversification and potential rebalancing using your live holdings, risk metrics, and Monte Carlo results.
                    </p>
                )}
            </div>
        </div>
    );
}
