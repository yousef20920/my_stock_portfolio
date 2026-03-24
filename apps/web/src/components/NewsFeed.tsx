"use client";

import { useState } from "react";
import { NewsArticle } from "@/lib/api";
import { ExternalLink, Newspaper } from "lucide-react";

interface NewsFeedProps {
    news: NewsArticle[];
}

export default function NewsFeed({ news }: NewsFeedProps) {
    const [now] = useState(() => Date.now());

    if (news.length === 0) {
        return (
            <div className="flex flex-col items-center justify-center py-10 text-muted-foreground">
                <Newspaper size={32} className="mb-2 opacity-40" />
                <p className="text-sm">No recent news available.</p>
            </div>
        );
    }

    const timeAgo = (dateStr: string) => {
        if (!dateStr) return "";
        const diff = now - new Date(dateStr).getTime();
        const hours = Math.floor(diff / 3600000);
        if (hours < 1) return "Just now";
        if (hours < 24) return `${hours}h ago`;
        const days = Math.floor(hours / 24);
        if (days < 7) return `${days}d ago`;
        return new Date(dateStr).toLocaleDateString("en-US", { month: "short", day: "numeric" });
    };

    return (
        <div className="space-y-3">
            {news.map((article, i) => (
                <a
                    key={i}
                    href={article.url || `https://news.google.com/search?q=${encodeURIComponent(article.title)}&hl=en-US&gl=US&ceid=US:en`}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="group block rounded-xl border border-border bg-card p-4 transition-all hover:border-primary/30 hover:shadow-md"
                >
                    <div className="flex items-start justify-between gap-3">
                        <div className="flex-1 min-w-0">
                            <h3 className="font-semibold text-sm leading-snug group-hover:text-primary transition-colors line-clamp-2">
                                {article.title}
                            </h3>
                            {article.summary && (
                                <p className="mt-1.5 text-xs text-muted-foreground line-clamp-2">
                                    {article.summary}
                                </p>
                            )}
                            <div className="mt-2 flex items-center gap-2 text-xs text-muted-foreground">
                                <span className="font-medium text-foreground/70">{article.source}</span>
                                <span>·</span>
                                <span>{timeAgo(article.published_at)}</span>
                                {article.ticker && (
                                    <>
                                        <span>·</span>
                                        <span className="rounded bg-muted px-1.5 py-0.5 font-mono text-[10px] font-bold">
                                            {article.ticker}
                                        </span>
                                    </>
                                )}
                            </div>
                        </div>
                        <ExternalLink size={14} className="mt-1 shrink-0 text-muted-foreground opacity-0 group-hover:opacity-100 transition-opacity" />
                    </div>
                </a>
            ))}
        </div>
    );
}
