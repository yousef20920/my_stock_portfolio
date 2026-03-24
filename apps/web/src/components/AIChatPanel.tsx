"use client";

import { Fragment, ReactNode, useEffect, useMemo, useRef, useState } from "react";
import { Bot, Loader2, Send, Sparkles, Trash2, PlugZap, Plug, Plus } from "lucide-react";
import { ChatMessage, fetchChatCapabilities, sendChatMessage } from "@/lib/api";

const LEGACY_STORAGE_KEY = "portfolio_ai_chat_history_v1";
const CONVERSATIONS_KEY = "portfolio_ai_chat_conversations_v2";
const ACTIVE_CONVERSATION_KEY = "portfolio_ai_active_conversation_v2";
const ACTIVE_SANDBOX_ID_KEY = "portfolio_active_sandbox_id";
const MAX_STORED_CONVERSATIONS = 30;
const MAX_STORED_MESSAGES = 200;
const MAX_CONTEXT_MESSAGES = 28;

const QUICK_PROMPTS = [
  "Give me a full diagnosis of my portfolio concentration and risk.",
  "Suggest a concrete rebalance plan with exact trims and target allocations.",
  "Give me 5 specific ETFs/stocks to consider now, with thesis, risks, and allocation range.",
  "In sandbox mode, show me how risk changes if I replace AAPL with BTC at 10%.",
];

interface StoredConversation {
  id: string;
  title: string;
  createdAt: number;
  updatedAt: number;
  messages: ChatMessage[];
}

type ContentBlock =
  | { type: "heading"; level: number; text: string }
  | { type: "paragraph"; text: string }
  | { type: "list"; items: string[] }
  | { type: "table"; headers: string[]; rows: string[][] }
  | { type: "hr" };

function isValidChatHistory(value: unknown): value is ChatMessage[] {
  if (!Array.isArray(value)) return false;
  return value.every(
    (item) =>
      item &&
      typeof item === "object" &&
      (item as ChatMessage).role &&
      (item as ChatMessage).content &&
      ((item as ChatMessage).role === "user" || (item as ChatMessage).role === "assistant") &&
      typeof (item as ChatMessage).content === "string",
  );
}

function isValidConversation(value: unknown): value is StoredConversation {
  if (!value || typeof value !== "object") return false;
  const candidate = value as StoredConversation;
  return (
    typeof candidate.id === "string" &&
    typeof candidate.title === "string" &&
    typeof candidate.createdAt === "number" &&
    typeof candidate.updatedAt === "number" &&
    isValidChatHistory(candidate.messages)
  );
}

function buildConversationTitle(messages: ChatMessage[]): string {
  const firstUserPrompt = messages.find((msg) => msg.role === "user")?.content.trim() || "";
  if (!firstUserPrompt) return "New chat";
  return firstUserPrompt.length > 56 ? `${firstUserPrompt.slice(0, 56)}...` : firstUserPrompt;
}

function buildConversationPreview(messages: ChatMessage[]): string {
  const last = messages[messages.length - 1];
  if (!last) return "No messages yet";
  const preview = last.content.replace(/\s+/g, " ").trim();
  return preview.length > 84 ? `${preview.slice(0, 84)}...` : preview;
}

function conversationTimeLabel(timestamp: number): string {
  const now = Date.now();
  const diffMs = Math.max(0, now - timestamp);
  const diffMinutes = Math.floor(diffMs / 60000);
  if (diffMinutes < 1) return "now";
  if (diffMinutes < 60) return `${diffMinutes}m`;
  const diffHours = Math.floor(diffMinutes / 60);
  if (diffHours < 24) return `${diffHours}h`;
  const diffDays = Math.floor(diffHours / 24);
  if (diffDays < 7) return `${diffDays}d`;
  return new Date(timestamp).toLocaleDateString();
}

function createConversation(seedMessages: ChatMessage[] = []): StoredConversation {
  const now = Date.now();
  return {
    id: `chat_${now}_${Math.random().toString(36).slice(2, 8)}`,
    title: buildConversationTitle(seedMessages),
    createdAt: now,
    updatedAt: now,
    messages: seedMessages.slice(-MAX_STORED_MESSAGES),
  };
}

function updateConversationById(
  conversations: StoredConversation[],
  id: string,
  updater: (conversation: StoredConversation) => StoredConversation,
): StoredConversation[] {
  return conversations.map((conversation) =>
    conversation.id === id ? updater(conversation) : conversation,
  );
}

function normalizeConversationOrder(conversations: StoredConversation[]): StoredConversation[] {
  return [...conversations]
    .sort((a, b) => b.updatedAt - a.updatedAt)
    .slice(0, MAX_STORED_CONVERSATIONS);
}

function parseTableRow(line: string): string[] {
  return line
    .trim()
    .replace(/^\|/, "")
    .replace(/\|$/, "")
    .split("|")
    .map((cell) => cell.trim());
}

function isHorizontalRule(line: string): boolean {
  return /^-{3,}$/.test(line.trim());
}

function isListLine(line: string): boolean {
  return /^\s*([-*]|\d+\.)\s+/.test(line);
}

function stripListPrefix(line: string): string {
  return line.replace(/^\s*([-*]|\d+\.)\s+/, "").trim();
}

function isTableDivider(line: string): boolean {
  const normalized = line.trim();
  return /^\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)+\|?$/.test(normalized);
}

function parseAssistantContent(content: string): ContentBlock[] {
  const lines = content.replace(/\r\n/g, "\n").split("\n");
  const blocks: ContentBlock[] = [];
  let i = 0;

  while (i < lines.length) {
    const line = lines[i];
    const trimmed = line.trim();

    if (!trimmed) {
      i += 1;
      continue;
    }

    if (isHorizontalRule(trimmed)) {
      blocks.push({ type: "hr" });
      i += 1;
      continue;
    }

    const headingMatch = trimmed.match(/^(#{1,4})\s+(.*)$/);
    if (headingMatch) {
      blocks.push({ type: "heading", level: headingMatch[1].length, text: headingMatch[2].trim() });
      i += 1;
      continue;
    }

    if (line.includes("|") && i + 1 < lines.length && isTableDivider(lines[i + 1])) {
      const headers = parseTableRow(line);
      i += 2;
      const rows: string[][] = [];

      while (i < lines.length) {
        const rowLine = lines[i].trim();
        if (!rowLine || !rowLine.includes("|")) break;
        rows.push(parseTableRow(rowLine));
        i += 1;
      }

      blocks.push({ type: "table", headers, rows });
      continue;
    }

    if (isListLine(line)) {
      const items: string[] = [];
      while (i < lines.length && isListLine(lines[i])) {
        items.push(stripListPrefix(lines[i]));
        i += 1;
      }
      blocks.push({ type: "list", items });
      continue;
    }

    const paragraphLines: string[] = [];
    while (i < lines.length) {
      const nextLine = lines[i];
      const nextTrimmed = nextLine.trim();
      const isBlockBoundary =
        !nextTrimmed ||
        isHorizontalRule(nextTrimmed) ||
        /^(#{1,4})\s+/.test(nextTrimmed) ||
        isListLine(nextLine) ||
        (nextLine.includes("|") && i + 1 < lines.length && isTableDivider(lines[i + 1]));
      if (isBlockBoundary) break;
      paragraphLines.push(nextLine.trim());
      i += 1;
    }

    blocks.push({ type: "paragraph", text: paragraphLines.join("\n") });
  }

  return blocks;
}

function renderInline(text: string): ReactNode[] {
  const parts = text.split(/(`[^`]+`|\*\*[^*]+\*\*)/g).filter(Boolean);

  return parts.map((part, index) => {
    if (part.startsWith("**") && part.endsWith("**")) {
      return (
        <strong key={index} className="font-semibold text-foreground">
          {part.slice(2, -2)}
        </strong>
      );
    }

    if (part.startsWith("`") && part.endsWith("`")) {
      return (
        <code key={index} className="rounded bg-muted px-1 py-0.5 font-mono text-[0.85em]">
          {part.slice(1, -1)}
        </code>
      );
    }

    return <Fragment key={index}>{part}</Fragment>;
  });
}

function renderParagraph(text: string): ReactNode {
  const lines = text.split("\n");
  return lines.map((line, lineIndex) => (
    <Fragment key={lineIndex}>
      {renderInline(line)}
      {lineIndex < lines.length - 1 ? <br /> : null}
    </Fragment>
  ));
}

function AssistantMessage({ content }: { content: string }) {
  const blocks = useMemo(() => parseAssistantContent(content), [content]);

  return (
    <div className="space-y-3">
      {blocks.map((block, index) => {
        if (block.type === "heading") {
          const baseClass = "font-semibold leading-tight text-foreground";
          if (block.level === 1) return <h1 key={index} className={`${baseClass} text-base`}>{renderInline(block.text)}</h1>;
          if (block.level === 2) return <h2 key={index} className={`${baseClass} text-sm`}>{renderInline(block.text)}</h2>;
          return <h3 key={index} className={`${baseClass} text-sm`}>{renderInline(block.text)}</h3>;
        }

        if (block.type === "hr") {
          return <hr key={index} className="border-border/80" />;
        }

        if (block.type === "list") {
          return (
            <ul key={index} className="list-disc space-y-1 pl-5 text-sm leading-6 text-foreground/95 marker:text-muted-foreground">
              {block.items.map((item, itemIndex) => (
                <li key={itemIndex}>{renderInline(item)}</li>
              ))}
            </ul>
          );
        }

        if (block.type === "table") {
          return (
            <div key={index} className="overflow-x-auto rounded-lg border border-border/70">
              <table className="w-full text-left text-xs">
                <thead className="bg-muted/40 text-muted-foreground">
                  <tr>
                    {block.headers.map((header, headerIndex) => (
                      <th key={headerIndex} className="px-3 py-2 font-semibold whitespace-nowrap">
                        {renderInline(header)}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {block.rows.map((row, rowIndex) => (
                    <tr key={rowIndex} className="border-t border-border/70">
                      {row.map((cell, cellIndex) => (
                        <td key={cellIndex} className="px-3 py-2 align-top whitespace-nowrap text-foreground/95">
                          {renderInline(cell)}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          );
        }

        return (
          <p key={index} className="text-sm leading-6 text-foreground/95 whitespace-pre-wrap">
            {renderParagraph(block.text)}
          </p>
        );
      })}
    </div>
  );
}

export default function AIChatPanel() {
  const [conversations, setConversations] = useState<StoredConversation[]>([]);
  const [activeConversationId, setActiveConversationId] = useState<string>("");
  const [input, setInput] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [mcpEnabled, setMcpEnabled] = useState(false);
  const [hydrated, setHydrated] = useState(false);

  const endOfMessagesRef = useRef<HTMLDivElement>(null);

  const orderedConversations = useMemo(
    () => normalizeConversationOrder(conversations),
    [conversations],
  );

  const activeConversation = useMemo(
    () => orderedConversations.find((conversation) => conversation.id === activeConversationId) || null,
    [orderedConversations, activeConversationId],
  );

  useEffect(() => {
    try {
      const raw = localStorage.getItem(CONVERSATIONS_KEY);
      const parsed = raw ? (JSON.parse(raw) as unknown) : null;

      if (Array.isArray(parsed)) {
        const validConversations = parsed.filter(isValidConversation);
        if (validConversations.length > 0) {
          const normalized = normalizeConversationOrder(validConversations);
          setConversations(normalized);

          const storedActive = localStorage.getItem(ACTIVE_CONVERSATION_KEY);
          if (storedActive && normalized.some((conversation) => conversation.id === storedActive)) {
            setActiveConversationId(storedActive);
          } else {
            setActiveConversationId(normalized[0].id);
          }

          setHydrated(true);
          return;
        }
      }

      const legacyRaw = localStorage.getItem(LEGACY_STORAGE_KEY);
      const legacyParsed: unknown = legacyRaw ? JSON.parse(legacyRaw) : null;
      if (isValidChatHistory(legacyParsed) && legacyParsed.length > 0) {
        const migrated = createConversation(legacyParsed.slice(-MAX_STORED_MESSAGES));
        setConversations([migrated]);
        setActiveConversationId(migrated.id);
        localStorage.removeItem(LEGACY_STORAGE_KEY);
      } else {
        const fresh = createConversation();
        setConversations([fresh]);
        setActiveConversationId(fresh.id);
      }
    } catch {
      const fallback = createConversation();
      setConversations([fallback]);
      setActiveConversationId(fallback.id);
    } finally {
      setHydrated(true);
    }
  }, []);

  useEffect(() => {
    if (!hydrated) return;
    localStorage.setItem(CONVERSATIONS_KEY, JSON.stringify(normalizeConversationOrder(conversations)));
    if (activeConversationId) {
      localStorage.setItem(ACTIVE_CONVERSATION_KEY, activeConversationId);
    }
  }, [conversations, activeConversationId, hydrated]);

  useEffect(() => {
    fetchChatCapabilities()
      .then((caps) => setMcpEnabled(Boolean(caps.mcp_enabled)))
      .catch(() => setMcpEnabled(false));
  }, []);

  useEffect(() => {
    endOfMessagesRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [activeConversation?.messages, isLoading]);

  const startNewChat = () => {
    const created = createConversation();
    setConversations((prev) => normalizeConversationOrder([created, ...prev]));
    setActiveConversationId(created.id);
    setInput("");
  };

  const clearAllHistory = () => {
    const fresh = createConversation();
    setConversations([fresh]);
    setActiveConversationId(fresh.id);
    setInput("");
    localStorage.removeItem(CONVERSATIONS_KEY);
    localStorage.removeItem(ACTIVE_CONVERSATION_KEY);
  };

  const sendMessage = async (text: string) => {
    const trimmed = text.trim();
    if (!trimmed || isLoading || !activeConversation) return;

    const conversationId = activeConversation.id;
    const userMessage: ChatMessage = { role: "user", content: trimmed };
    const nextMessages = [...activeConversation.messages, userMessage].slice(-MAX_STORED_MESSAGES);

    setConversations((prev) =>
      normalizeConversationOrder(
        updateConversationById(prev, conversationId, (conversation) => ({
          ...conversation,
          messages: nextMessages,
          title: buildConversationTitle(nextMessages),
          updatedAt: Date.now(),
        })),
      ),
    );

    setInput("");
    setIsLoading(true);

    try {
      const contextWindow = nextMessages.slice(-MAX_CONTEXT_MESSAGES);
      const sandboxId = localStorage.getItem(ACTIVE_SANDBOX_ID_KEY) || undefined;
      const reply = await sendChatMessage(contextWindow, sandboxId);
      const assistantMessage: ChatMessage = { role: "assistant", content: reply };

      setConversations((prev) =>
        normalizeConversationOrder(
          updateConversationById(prev, conversationId, (conversation) => {
            const updatedMessages = [...conversation.messages, assistantMessage].slice(-MAX_STORED_MESSAGES);
            return {
              ...conversation,
              messages: updatedMessages,
              title: buildConversationTitle(updatedMessages),
              updatedAt: Date.now(),
            };
          }),
        ),
      );
    } catch {
      setConversations((prev) =>
        normalizeConversationOrder(
          updateConversationById(prev, conversationId, (conversation) => {
            const updatedMessages = [
              ...conversation.messages,
              {
                role: "assistant" as const,
                content: "I couldn't reach the AI service right now. Please try again.",
              },
            ].slice(-MAX_STORED_MESSAGES);

            return {
              ...conversation,
              messages: updatedMessages,
              title: buildConversationTitle(updatedMessages),
              updatedAt: Date.now(),
            };
          }),
        ),
      );
    } finally {
      setIsLoading(false);
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    await sendMessage(input);
  };

  return (
    <section className="rounded-xl border border-border bg-card shadow-sm">
      <div className="flex items-center justify-between border-b border-border px-4 py-3">
        <div className="flex items-center gap-2">
          <Sparkles size={16} className="text-emerald-500" />
          <h2 className="text-sm font-semibold uppercase tracking-wider">AI Assistant</h2>
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={startNewChat}
            className="inline-flex items-center gap-1 rounded-md border border-border px-2 py-1 text-xs text-muted-foreground transition-colors hover:bg-muted"
            type="button"
          >
            <Plus size={12} />
            New
          </button>
          <button
            onClick={clearAllHistory}
            className="inline-flex items-center gap-1 rounded-md border border-border px-2 py-1 text-xs text-muted-foreground transition-colors hover:bg-muted"
            type="button"
          >
            <Trash2 size={12} />
            Clear
          </button>
        </div>
      </div>

      <div className="flex items-center justify-between border-b border-border/80 px-4 py-2 text-[11px] text-muted-foreground">
        <span>History is saved in this browser.</span>
        <span className="inline-flex items-center gap-1">
          {mcpEnabled ? <PlugZap size={12} className="text-emerald-500" /> : <Plug size={12} />}
          {mcpEnabled ? "MCP ideas connected" : "MCP ideas not connected"}
        </span>
      </div>

      <div className="border-b border-border/80 px-3 py-3">
        <div className="mb-2 text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">Chat History</div>
        <div className="max-h-36 space-y-1 overflow-y-auto pr-1">
          {orderedConversations.map((conversation) => {
            const active = conversation.id === activeConversationId;
            return (
              <button
                key={conversation.id}
                type="button"
                onClick={() => setActiveConversationId(conversation.id)}
                className={`w-full rounded-md border px-3 py-2 text-left transition-colors ${
                  active
                    ? "border-primary/40 bg-primary/10"
                    : "border-border bg-background hover:bg-muted"
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <p className="truncate text-xs font-semibold text-foreground">{conversation.title}</p>
                  <span className="shrink-0 text-[10px] text-muted-foreground">
                    {conversationTimeLabel(conversation.updatedAt)}
                  </span>
                </div>
                <p className="mt-1 truncate text-[11px] text-muted-foreground">
                  {buildConversationPreview(conversation.messages)}
                </p>
              </button>
            );
          })}
        </div>
      </div>

      <div className="min-h-[460px] max-h-[62vh] overflow-y-auto p-4 md:p-5 space-y-4">
        {activeConversation && activeConversation.messages.length === 0 ? (
          <div className="flex h-full flex-col justify-center gap-4">
            <div className="rounded-lg border border-border/80 bg-muted/20 p-4 text-sm text-muted-foreground">
              <div className="mb-2 inline-flex items-center gap-2 text-foreground">
                <Bot size={14} />
                <span className="font-semibold">Ask anything about your portfolio, risk, news, or ideas.</span>
              </div>
              <p>
                The assistant has access to your app data (holdings, sector allocation, risk metrics, Monte Carlo, news, and commodities).
              </p>
            </div>

            <div className="space-y-2">
              {QUICK_PROMPTS.map((prompt) => (
                <button
                  key={prompt}
                  type="button"
                  onClick={() => sendMessage(prompt)}
                  className="w-full rounded-lg border border-border bg-background px-3 py-2 text-left text-xs text-foreground transition-colors hover:bg-muted"
                >
                  {prompt}
                </button>
              ))}
            </div>
          </div>
        ) : (
          activeConversation?.messages.map((msg, index) => (
            <div key={`${msg.role}-${index}`} className={`flex ${msg.role === "user" ? "justify-end" : "justify-start"}`}>
              {msg.role === "user" ? (
                <div className="max-w-[88%] rounded-2xl rounded-tr-sm bg-primary px-4 py-2 text-sm leading-6 text-primary-foreground">
                  <span className="whitespace-pre-wrap">{msg.content}</span>
                </div>
              ) : (
                <div className="w-full max-w-none rounded-2xl rounded-tl-sm border border-border bg-muted/40 px-4 py-3">
                  <AssistantMessage content={msg.content} />
                </div>
              )}
            </div>
          ))
        )}

        {isLoading && (
          <div className="flex justify-start">
            <div className="inline-flex items-center gap-2 rounded-2xl rounded-tl-sm border border-border bg-muted/40 px-3 py-2 text-sm text-muted-foreground">
              <Loader2 size={14} className="animate-spin" />
              <span>Thinking...</span>
            </div>
          </div>
        )}

        <div ref={endOfMessagesRef} className="h-0" />
      </div>

      <div className="border-t border-border p-3">
        <form
          onSubmit={handleSubmit}
          className="flex items-center gap-2 rounded-xl border border-border bg-background px-2 py-2 focus-within:border-primary/50"
        >
          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="Ask for analysis, rebalance, or ETF/stock ideas..."
            className="flex-1 bg-transparent px-2 text-sm outline-none placeholder:text-muted-foreground/80"
            disabled={isLoading || !hydrated}
          />
          <button
            type="submit"
            disabled={!input.trim() || isLoading || !hydrated}
            className="inline-flex h-8 w-8 items-center justify-center rounded-full text-primary transition-colors hover:bg-primary/10 disabled:opacity-50"
          >
            <Send size={16} />
          </button>
        </form>
      </div>
    </section>
  );
}
