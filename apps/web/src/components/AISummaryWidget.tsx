"use client";

import { useState } from "react";
import { Sparkles, Loader2 } from "lucide-react";
import { fetchPortfolioSummary, fetchStockSummary } from "@/lib/api";

interface AISummaryWidgetProps {
    type: "portfolio" | "stock";
    ticker?: string;
}

export default function AISummaryWidget({ type, ticker }: AISummaryWidgetProps) {
    const [summary, setSummary] = useState<string | null>(null);
    const [isLoading, setIsLoading] = useState(false);
    const [error, setError] = useState<string | null>(null);

    const loadSummary = async () => {
        setIsLoading(true);
        setError(null);
        try {
            if (type === "stock" && ticker) {
                const text = await fetchStockSummary(ticker);
                setSummary(text);
            } else if (type === "portfolio") {
                const text = await fetchPortfolioSummary();
                setSummary(text);
            }
        } catch {
            setError("Failed to generate AI summary.");
        } finally {
            setIsLoading(false);
        }
    };

    return (
        <div className="rounded-2xl border border-primary/20 bg-gradient-to-br from-primary/5 via-card to-card p-5 shadow-sm relative overflow-hidden">
            <div className="absolute top-0 right-0 p-4 opacity-10">
                <Sparkles size={120} />
            </div>

            <div className="relative z-10 flex items-center justify-between">
                <div className="flex items-center gap-2 text-primary">
                    <Sparkles size={18} />
                    <h2 className="text-sm font-bold uppercase tracking-wider">AI Analysis</h2>
                </div>

                {!summary && !isLoading && (
                    <button
                        onClick={loadSummary}
                        className="rounded-full bg-primary/10 px-3 py-1.5 text-xs font-semibold text-primary transition-colors hover:bg-primary/20"
                    >
                        Generate
                    </button>
                )}
            </div>

            <div className="relative z-10 mt-4 min-h-[60px]">
                {isLoading ? (
                    <div className="flex h-[60px] items-center gap-3 text-muted-foreground">
                        <Loader2 size={16} className="animate-spin" />
                        <span className="text-sm">Analyzing {type === "stock" ? ticker : "portfolio"}...</span>
                    </div>
                ) : error ? (
                    <div className="text-sm text-red-500">{error}</div>
                ) : summary ? (
                    <div className="prose prose-sm dark:prose-invert max-w-none">
                        {/* Simple Markdown rendering by splitting paragraphs and bolding */}
                        {summary.split("\n\n").map((para, i) => {
                            // Extract bold tags **text** -> <strong>text</strong> (simplified)
                            const formattedPara = para.split(/(\*\*.*?\*\*)/).map((chunk, j) => {
                                if (chunk.startsWith("**") && chunk.endsWith("**")) {
                                    return <strong key={j} className="text-foreground">{chunk.slice(2, -2)}</strong>;
                                }
                                return chunk;
                            });

                            return (
                                <p key={i} className="text-muted-foreground leading-relaxed">
                                    {formattedPara}
                                </p>
                            );
                        })}
                    </div>
                ) : (
                    <p className="text-sm text-muted-foreground">
                        Click generate to receive an AI-powered summary of {type === "stock" ? `the latest data for ${ticker}` : "your current holdings and performance"}.
                    </p>
                )}
            </div>
        </div>
    );
}
