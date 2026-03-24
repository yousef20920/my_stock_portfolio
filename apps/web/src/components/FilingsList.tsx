"use client";

import { Filing } from "@/lib/api";
import { FileText, ExternalLink } from "lucide-react";

interface FilingsListProps {
    filings: Filing[];
}

const FORM_COLORS: Record<string, string> = {
    "10-K": "bg-blue-500/15 text-blue-400",
    "10-Q": "bg-purple-500/15 text-purple-400",
    "8-K": "bg-amber-500/15 text-amber-400",
};

export default function FilingsList({ filings }: FilingsListProps) {
    if (filings.length === 0) {
        return (
            <div className="flex flex-col items-center justify-center py-10 text-muted-foreground">
                <FileText size={32} className="mb-2 opacity-40" />
                <p className="text-sm">No recent filings found.</p>
            </div>
        );
    }

    return (
        <div className="space-y-2">
            {filings.map((filing, i) => (
                <a
                    key={i}
                    href={filing.source_url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="group flex items-center gap-3 rounded-xl border border-border bg-card px-4 py-3 transition-all hover:border-primary/30 hover:shadow-md"
                >
                    <span
                        className={`shrink-0 rounded-lg px-2.5 py-1 text-xs font-bold ${FORM_COLORS[filing.form_type] || "bg-muted text-muted-foreground"
                            }`}
                    >
                        {filing.form_type}
                    </span>

                    <div className="flex-1 min-w-0">
                        <p className="text-sm font-medium truncate group-hover:text-primary transition-colors">
                            {filing.summary || `${filing.ticker} ${filing.form_type}`}
                        </p>
                        {filing.description && filing.description !== `${filing.form_type} Filing` && (
                            <p className="text-xs text-muted-foreground truncate">{filing.description}</p>
                        )}
                        <p className="text-xs text-muted-foreground">
                            Filed{" "}
                            {filing.filed_at
                                ? new Date(filing.filed_at).toLocaleDateString("en-US", {
                                    year: "numeric",
                                    month: "short",
                                    day: "numeric",
                                })
                                : "—"}
                        </p>
                    </div>

                    <ExternalLink
                        size={14}
                        className="shrink-0 text-muted-foreground opacity-0 group-hover:opacity-100 transition-opacity"
                    />
                </a>
            ))}
        </div>
    );
}
