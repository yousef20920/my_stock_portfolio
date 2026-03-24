"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { RefreshCw, FlaskConical, Plus, Trash2, Zap } from "lucide-react";
import {
    Holding,
    MonteCarloResponse,
    RiskAnalysisResponse,
    SandboxAllocationInput,
    SandboxAnalyticsResponse,
    createSandboxSession,
    fetchSandboxMetrics,
    fetchSandboxState,
    updateSandboxHoldings,
} from "@/lib/api";
import { useCurrency } from "@/components/CurrencyProvider";
import InvestmentPolicyWizard from "@/components/InvestmentPolicyWizard";

interface RiskDashboardProps {
    risk: RiskAnalysisResponse | null;
    monteCarlo: MonteCarloResponse | null;
    loading: boolean;
    error: string;
    onRefresh: () => void;
    holdings?: Holding[];
}

const ACTIVE_SANDBOX_ID_KEY = "portfolio_active_sandbox_id";
const SAVED_SANDBOX_SCENARIOS_KEY = "portfolio_saved_sandbox_scenarios_v1";
const MAX_SAVED_SANDBOX_SCENARIOS = 20;
const LONG_TERM_YEARS = [5, 10, 20, 30] as const;

interface SavedSandboxScenario {
    id: string;
    name: string;
    created_at: string;
    allocations: SandboxAllocationInput[];
}

interface LongTermProjectionRow {
    years: number;
    futureValue: number;
    totalContributed: number;
    estimatedGain: number;
}

function sanitizeTicker(value: string): string {
    return value.trim().toUpperCase();
}

function sanitizeAllocations(allocations: SandboxAllocationInput[]): SandboxAllocationInput[] {
    return allocations
        .map((row) => ({
            ticker: sanitizeTicker(row.ticker),
            weight: Number(row.weight),
        }))
        .filter((row) => row.ticker && Number.isFinite(row.weight) && row.weight > 0);
}

function isSavedSandboxScenario(value: unknown): value is SavedSandboxScenario {
    if (!value || typeof value !== "object") return false;
    const row = value as SavedSandboxScenario;
    if (typeof row.id !== "string" || typeof row.name !== "string" || typeof row.created_at !== "string") return false;
    if (!Array.isArray(row.allocations)) return false;
    return row.allocations.every((item) => {
        const ticker = typeof item?.ticker === "string" ? item.ticker : "";
        const weight = Number(item?.weight);
        return ticker.trim().length > 0 && Number.isFinite(weight) && weight > 0;
    });
}

function parseNumber(value: string, fallback: number = 0): number {
    const parsed = Number(value);
    return Number.isFinite(parsed) ? parsed : fallback;
}

function calculateLongTermProjection(
    initialPrincipal: number,
    monthlyContribution: number,
    annualReturnPct: number,
    years: number,
): LongTermProjectionRow {
    const months = years * 12;
    const monthlyRate = annualReturnPct / 100 / 12;
    const totalContributed = initialPrincipal + (monthlyContribution * months);

    let futureValue = totalContributed;
    if (Math.abs(monthlyRate) > 1e-9) {
        const growthFactor = Math.pow(1 + monthlyRate, months);
        futureValue = (initialPrincipal * growthFactor) + (monthlyContribution * ((growthFactor - 1) / monthlyRate));
    }

    return {
        years,
        futureValue,
        totalContributed,
        estimatedGain: futureValue - totalContributed,
    };
}

function allocationsFromHoldings(holdings: Holding[]): SandboxAllocationInput[] {
    if (!holdings.length) return [];

    const rows = holdings.map((h) => {
        const value = h.market_value ?? h.cost_basis ?? (h.quantity * h.avg_cost);
        return {
            ticker: sanitizeTicker(h.ticker),
            value: value > 0 ? value : 0,
        };
    });

    const total = rows.reduce((sum, row) => sum + row.value, 0);
    if (total <= 0) {
        const equal = 100 / rows.length;
        return rows.map((row) => ({ ticker: row.ticker, weight: Number(equal.toFixed(4)) }));
    }

    return rows.map((row) => ({
        ticker: row.ticker,
        weight: Number(((row.value / total) * 100).toFixed(4)),
    }));
}

export default function RiskDashboard({
    risk,
    monteCarlo,
    loading,
    error,
    onRefresh,
    holdings = [],
}: RiskDashboardProps) {
    const { formatCurrency } = useCurrency();

    const [sandboxEnabled, setSandboxEnabled] = useState(false);
    const [sandboxId, setSandboxId] = useState<string | null>(null);
    const [sandboxAllocations, setSandboxAllocations] = useState<SandboxAllocationInput[]>([]);
    const [sandboxResult, setSandboxResult] = useState<SandboxAnalyticsResponse | null>(null);
    const [sandboxLoading, setSandboxLoading] = useState(false);
    const [sandboxError, setSandboxError] = useState("");
    const [sandboxNotice, setSandboxNotice] = useState("");

    const [newTicker, setNewTicker] = useState("");
    const [newWeight, setNewWeight] = useState("5");
    const [scenarioName, setScenarioName] = useState("");
    const [savedScenarios, setSavedScenarios] = useState<SavedSandboxScenario[]>([]);
    const [startingAmount, setStartingAmount] = useState("");
    const [monthlyContribution, setMonthlyContribution] = useState("500");
    const [expectedAnnualReturn, setExpectedAnnualReturn] = useState("8");

    const sandboxUpdatedAtRef = useRef<string>("");

    useEffect(() => {
        if (sandboxEnabled) return;
        setSandboxAllocations(allocationsFromHoldings(holdings));
    }, [holdings, sandboxEnabled]);

    useEffect(() => {
        const saved = localStorage.getItem(ACTIVE_SANDBOX_ID_KEY);
        if (saved) setSandboxId(saved);
    }, []);

    useEffect(() => {
        try {
            const raw = localStorage.getItem(SAVED_SANDBOX_SCENARIOS_KEY);
            if (!raw) return;
            const parsed: unknown = JSON.parse(raw);
            if (!Array.isArray(parsed)) return;

            const valid = parsed
                .filter(isSavedSandboxScenario)
                .slice(0, MAX_SAVED_SANDBOX_SCENARIOS);
            setSavedScenarios(valid);
        } catch {
            // Ignore malformed local storage payloads.
        }
    }, []);

    const totalSandboxWeight = useMemo(
        () => sandboxAllocations.reduce((sum, row) => sum + (Number.isFinite(row.weight) ? row.weight : 0), 0),
        [sandboxAllocations],
    );

    const activeRisk = sandboxEnabled ? (sandboxResult?.risk ?? risk) : risk;
    const longTermRows = useMemo(() => {
        const defaultStart = activeRisk?.portfolio_value ?? 0;
        const initialPrincipal = Math.max(0, parseNumber(startingAmount, defaultStart));
        const monthly = Math.max(0, parseNumber(monthlyContribution, 0));
        const annual = Math.min(100, Math.max(-95, parseNumber(expectedAnnualReturn, 8)));

        return LONG_TERM_YEARS.map((years) =>
            calculateLongTermProjection(initialPrincipal, monthly, annual, years),
        );
    }, [activeRisk?.portfolio_value, expectedAnnualReturn, monthlyContribution, startingAmount]);

    const formatPct = (val: number | null | undefined) => {
        if (val == null) return "—";
        return `${val >= 0 ? "+" : ""}${(val * 100).toFixed(2)}%`;
    };

    const formatRatio = (val: number | null | undefined, digits: number = 2) => {
        if (val == null) return "—";
        return val.toFixed(digits);
    };

    const loadSandboxStateAndMetrics = async (sid: string) => {
        const state = await fetchSandboxState(sid);
        setSandboxAllocations(state.allocations);
        sandboxUpdatedAtRef.current = state.updated_at;

        const metrics = await fetchSandboxMetrics(sid, 252, 1500);
        setSandboxResult(metrics);
    };

    const ensureSandboxSession = async (): Promise<string> => {
        const existing = sandboxId || localStorage.getItem(ACTIVE_SANDBOX_ID_KEY);
        if (existing) {
            setSandboxId(existing);
            return existing;
        }

        const created = await createSandboxSession(risk?.portfolio_value);
        const sid = created.sandbox_id;
        setSandboxId(sid);
        localStorage.setItem(ACTIVE_SANDBOX_ID_KEY, sid);
        return sid;
    };

    const runSandboxWith = async (allocations: SandboxAllocationInput[]) => {
        const cleaned = sanitizeAllocations(allocations);

        if (!cleaned.length) {
            setSandboxError("Add at least one sandbox allocation with positive weight.");
            return;
        }

        setSandboxLoading(true);
        setSandboxError("");
        setSandboxNotice("");
        try {
            const sid = await ensureSandboxSession();
            const state = await updateSandboxHoldings(sid, cleaned, true);
            setSandboxAllocations(state.allocations);
            sandboxUpdatedAtRef.current = state.updated_at;

            const metrics = await fetchSandboxMetrics(sid, 252, 1500);
            setSandboxResult(metrics);
        } catch {
            setSandboxError("Failed to run sandbox analytics.");
        } finally {
            setSandboxLoading(false);
        }
    };

    const toggleSandbox = async () => {
        if (sandboxEnabled) {
            setSandboxEnabled(false);
            setSandboxError("");
            setSandboxNotice("");
            setSandboxResult(null);
            localStorage.removeItem(ACTIVE_SANDBOX_ID_KEY);
            setSandboxId(null);
            return;
        }

        setSandboxEnabled(true);
        setSandboxLoading(true);
        setSandboxError("");
        try {
            const sid = await ensureSandboxSession();
            await loadSandboxStateAndMetrics(sid);
        } catch {
            setSandboxError("Failed to initialize sandbox session.");
        } finally {
            setSandboxLoading(false);
        }
    };

    const runSandbox = async () => {
        await runSandboxWith(sandboxAllocations);
    };

    const applyReplaceAaplWithBtc10 = async () => {
        const rows = sanitizeAllocations(sandboxAllocations);

        const others = rows.filter((row) => row.ticker !== "AAPL" && row.ticker !== "BTC");

        const targetBtc = 10;
        const remaining = 100 - targetBtc;
        const othersTotal = others.reduce((sum, row) => sum + row.weight, 0);

        if (others.length === 0 || othersTotal <= 0) {
            const fallback = [{ ticker: "BTC", weight: 100 }];
            setSandboxEnabled(true);
            setSandboxAllocations(fallback);
            await runSandboxWith(fallback);
            return;
        }

        const next: SandboxAllocationInput[] = [];
        for (const row of others) {
            next.push({
                ticker: row.ticker,
                weight: Number(((row.weight / othersTotal) * remaining).toFixed(4)),
            });
        }

        if (next.every((row) => row.ticker !== "BTC")) {
            next.push({ ticker: "BTC", weight: targetBtc });
        } else {
            const btcIdx = next.findIndex((row) => row.ticker === "BTC");
            next[btcIdx] = { ...next[btcIdx], weight: targetBtc };
        }

        setSandboxEnabled(true);
        setSandboxAllocations(next);
        await runSandboxWith(next);
    };

    const resetSandboxToLive = async () => {
        setSandboxLoading(true);
        setSandboxError("");
        setSandboxNotice("");
        try {
            const created = await createSandboxSession(risk?.portfolio_value);
            const sid = created.sandbox_id;
            setSandboxId(sid);
            localStorage.setItem(ACTIVE_SANDBOX_ID_KEY, sid);
            await loadSandboxStateAndMetrics(sid);
        } catch {
            setSandboxError("Failed to reset sandbox to live holdings.");
        } finally {
            setSandboxLoading(false);
        }
    };

    const updateAllocationWeight = (ticker: string, weight: number) => {
        setSandboxAllocations((prev) =>
            prev.map((row) => (row.ticker === ticker ? { ...row, weight: Number.isFinite(weight) ? weight : 0 } : row)),
        );
    };

    const removeAllocation = (ticker: string) => {
        setSandboxAllocations((prev) => prev.filter((row) => row.ticker !== ticker));
    };

    const addAllocation = () => {
        const ticker = sanitizeTicker(newTicker);
        const weight = Number(newWeight);
        if (!ticker || !Number.isFinite(weight) || weight <= 0) return;

        setSandboxAllocations((prev) => {
            const existing = prev.find((row) => row.ticker === ticker);
            if (existing) {
                return prev.map((row) => (row.ticker === ticker ? { ...row, weight } : row));
            }
            return [...prev, { ticker, weight }];
        });

        setNewTicker("");
        setNewWeight("5");
    };

    const persistSavedScenarios = (next: SavedSandboxScenario[]) => {
        const bounded = next.slice(0, MAX_SAVED_SANDBOX_SCENARIOS);
        setSavedScenarios(bounded);
        localStorage.setItem(SAVED_SANDBOX_SCENARIOS_KEY, JSON.stringify(bounded));
    };

    const saveCurrentSandboxScenario = () => {
        const cleaned = sanitizeAllocations(sandboxAllocations);
        if (!cleaned.length) {
            setSandboxError("Add at least one sandbox allocation before saving.");
            setSandboxNotice("");
            return;
        }

        const label = scenarioName.trim() || `Sandbox ${new Date().toLocaleString()}`;
        const snapshot: SavedSandboxScenario = {
            id: `sbx_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`,
            name: label,
            created_at: new Date().toISOString(),
            allocations: cleaned,
        };

        persistSavedScenarios([snapshot, ...savedScenarios]);
        setScenarioName("");
        setSandboxError("");
        setSandboxNotice(`Saved sandbox session "${label}".`);
    };

    const loadSavedSandboxScenario = async (snapshot: SavedSandboxScenario) => {
        setSandboxEnabled(true);
        setSandboxAllocations(snapshot.allocations);
        setScenarioName(snapshot.name);
        await runSandboxWith(snapshot.allocations);
        setSandboxNotice(`Loaded "${snapshot.name}".`);
    };

    const deleteSavedSandboxScenario = (scenarioId: string) => {
        const next = savedScenarios.filter((row) => row.id !== scenarioId);
        persistSavedScenarios(next);
    };

    useEffect(() => {
        if (!sandboxEnabled || !sandboxId) return;

        const timer = setInterval(async () => {
            try {
                const state = await fetchSandboxState(sandboxId);
                if (state.updated_at !== sandboxUpdatedAtRef.current) {
                    setSandboxAllocations(state.allocations);
                    sandboxUpdatedAtRef.current = state.updated_at;
                    const metrics = await fetchSandboxMetrics(sandboxId, 252, 1500);
                    setSandboxResult(metrics);
                }
            } catch {
                // Ignore intermittent polling failures.
            }
        }, 5000);

        return () => clearInterval(timer);
    }, [sandboxEnabled, sandboxId]);

    useEffect(() => {
        if (startingAmount) return;
        if (!activeRisk?.portfolio_value || !Number.isFinite(activeRisk.portfolio_value)) return;
        setStartingAmount(activeRisk.portfolio_value.toFixed(2));
    }, [activeRisk?.portfolio_value, startingAmount]);

    return (
        <div className="rounded-xl border border-border bg-card p-6 space-y-6">
            <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 className="text-sm font-semibold uppercase tracking-wider text-muted-foreground">
                    Risk Dashboard (Phase 4)
                </h2>
                <div className="flex items-center gap-2">
                    <button
                        onClick={toggleSandbox}
                        className={`inline-flex items-center gap-1.5 rounded-lg border px-3 py-1.5 text-xs font-semibold transition-colors ${sandboxEnabled
                            ? "border-amber-500/40 bg-amber-500/15 text-amber-400"
                            : "border-border text-muted-foreground hover:bg-muted hover:text-foreground"
                            }`}
                    >
                        <FlaskConical size={14} />
                        {sandboxEnabled ? "Sandbox On" : "Sandbox Off"}
                    </button>
                    <button
                        onClick={onRefresh}
                        className="inline-flex items-center gap-1.5 rounded-lg border border-border px-3 py-1.5 text-xs font-semibold text-muted-foreground transition-colors hover:bg-muted hover:text-foreground"
                    >
                        <RefreshCw size={14} className={loading ? "animate-spin" : ""} />
                        Refresh
                    </button>
                </div>
            </div>

            {error && !sandboxEnabled && (
                <div className="rounded-lg border border-destructive/30 bg-destructive/10 px-4 py-3 text-sm text-destructive">
                    {error}
                </div>
            )}

            {sandboxEnabled && (
                <div className="rounded-lg border border-amber-500/30 bg-amber-500/10 p-4 space-y-4">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                        <p className="text-sm text-foreground">
                            Sandbox mode is non-destructive. Your real holdings in the database are not changed.
                        </p>
                        <p className="text-xs text-muted-foreground">
                            Session: <span className="font-mono">{sandboxId ?? "initializing..."}</span>
                        </p>
                    </div>

                    <div className="flex flex-wrap items-center justify-between gap-2">
                        <p className="text-xs text-muted-foreground">
                            Total entered weight: <span className="font-mono">{totalSandboxWeight.toFixed(2)}%</span> (auto-normalized on run)
                        </p>
                    </div>

                    <div className="space-y-2">
                        {sandboxAllocations.map((row) => (
                            <div key={row.ticker} className="grid grid-cols-[1fr_120px_auto] items-center gap-2">
                                <div className="rounded-md border border-border/70 bg-background px-3 py-2 text-sm font-semibold">
                                    {row.ticker}
                                </div>
                                <input
                                    type="number"
                                    step="0.01"
                                    value={row.weight}
                                    onChange={(e) => updateAllocationWeight(row.ticker, Number(e.target.value))}
                                    className="w-full rounded-md border border-border bg-background px-2 py-2 text-sm"
                                />
                                <button
                                    onClick={() => removeAllocation(row.ticker)}
                                    className="inline-flex h-9 w-9 items-center justify-center rounded-md border border-border text-muted-foreground hover:bg-muted"
                                >
                                    <Trash2 size={14} />
                                </button>
                            </div>
                        ))}
                    </div>

                    <div className="grid grid-cols-[1fr_120px_auto] gap-2">
                        <input
                            value={newTicker}
                            onChange={(e) => setNewTicker(e.target.value)}
                            placeholder="Ticker (e.g. BTC, XLE)"
                            className="rounded-md border border-border bg-background px-3 py-2 text-sm"
                        />
                        <input
                            type="number"
                            step="0.01"
                            value={newWeight}
                            onChange={(e) => setNewWeight(e.target.value)}
                            placeholder="Weight %"
                            className="rounded-md border border-border bg-background px-2 py-2 text-sm"
                        />
                        <button
                            onClick={addAllocation}
                            className="inline-flex items-center justify-center gap-1 rounded-md border border-border px-2 py-2 text-sm text-muted-foreground hover:bg-muted"
                        >
                            <Plus size={14} />
                        </button>
                    </div>

                    <div className="flex flex-wrap gap-2">
                        <button
                            onClick={applyReplaceAaplWithBtc10}
                            className="inline-flex items-center gap-1 rounded-md border border-border px-3 py-1.5 text-xs text-muted-foreground hover:bg-muted"
                        >
                            <Zap size={12} /> Replace AAPL with BTC 10%
                        </button>
                    </div>

                    <div className="rounded-md border border-border/70 bg-background/80 p-3 space-y-2">
                        <p className="text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">
                            Saved Sandbox Sessions
                        </p>
                        <div className="grid gap-2 sm:grid-cols-[1fr_auto]">
                            <input
                                value={scenarioName}
                                onChange={(e) => setScenarioName(e.target.value)}
                                placeholder="Scenario name (optional)"
                                className="rounded-md border border-border bg-background px-3 py-2 text-sm"
                            />
                            <button
                                onClick={saveCurrentSandboxScenario}
                                className="rounded-md border border-border px-3 py-2 text-xs text-muted-foreground hover:bg-muted"
                            >
                                Save Session
                            </button>
                        </div>

                        {savedScenarios.length === 0 ? (
                            <p className="text-xs text-muted-foreground">No saved sandbox sessions yet.</p>
                        ) : (
                            <div className="max-h-44 space-y-1.5 overflow-y-auto pr-1">
                                {savedScenarios.map((scenario) => (
                                    <div
                                        key={scenario.id}
                                        className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-border/70 bg-card px-3 py-2"
                                    >
                                        <div className="min-w-0">
                                            <p className="truncate text-xs font-semibold text-foreground">{scenario.name}</p>
                                            <p className="text-[11px] text-muted-foreground">
                                                {new Date(scenario.created_at).toLocaleString()} · {scenario.allocations.length} tickers
                                            </p>
                                        </div>
                                        <div className="flex items-center gap-2">
                                            <button
                                                onClick={() => loadSavedSandboxScenario(scenario)}
                                                className="rounded-md border border-border px-2 py-1 text-[11px] text-muted-foreground hover:bg-muted"
                                            >
                                                Load
                                            </button>
                                            <button
                                                onClick={() => deleteSavedSandboxScenario(scenario.id)}
                                                className="rounded-md border border-border px-2 py-1 text-[11px] text-muted-foreground hover:bg-muted"
                                            >
                                                Delete
                                            </button>
                                        </div>
                                    </div>
                                ))}
                            </div>
                        )}
                    </div>

                    <div className="flex flex-wrap items-center gap-2">
                        <button
                            onClick={runSandbox}
                            disabled={sandboxLoading}
                            className="rounded-md bg-amber-500/20 px-3 py-2 text-xs font-semibold text-amber-300 hover:bg-amber-500/30 disabled:opacity-60"
                        >
                            {sandboxLoading ? "Running..." : "Run Sandbox"}
                        </button>
                        <button
                            onClick={resetSandboxToLive}
                            className="rounded-md border border-border px-3 py-2 text-xs text-muted-foreground hover:bg-muted"
                        >
                            Reset to Live Weights
                        </button>
                    </div>

                    {sandboxError && (
                        <div className="rounded-md border border-destructive/30 bg-destructive/10 px-3 py-2 text-xs text-destructive">
                            {sandboxError}
                        </div>
                    )}

                    {sandboxNotice && (
                        <div className="rounded-md border border-emerald-500/30 bg-emerald-500/10 px-3 py-2 text-xs text-emerald-400">
                            {sandboxNotice}
                        </div>
                    )}
                </div>
            )}

            {!activeRisk ? (
                <p className="text-sm text-muted-foreground">No risk data available yet.</p>
            ) : (
                <>
                    <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
                        <MetricCard label="Annual Return" value={formatPct(activeRisk.risk.annualized_return)} />
                        <MetricCard label="Annual Volatility" value={formatPct(activeRisk.risk.annualized_volatility)} />
                        <MetricCard label="Daily VaR (95%)" value={formatPct(activeRisk.risk.daily_var_95)} />
                        <MetricCard label="Largest Weight" value={formatPct(activeRisk.concentration.largest_weight)} />
                    </div>

                    <div className="grid gap-6 lg:grid-cols-2">
                        <div className="rounded-lg border border-border bg-muted/20 p-4">
                            <h3 className="text-xs font-semibold uppercase tracking-wider text-muted-foreground mb-3">
                                Concentration
                            </h3>
                            <div className="space-y-2 text-sm">
                                <p>HHI: <span className="font-mono">{formatRatio(activeRisk.concentration.hhi, 4)}</span></p>
                                <p>Effective Holdings: <span className="font-mono">{formatRatio(activeRisk.concentration.effective_holdings, 2)}</span></p>
                            </div>
                            <div className="mt-4 space-y-1.5">
                                {activeRisk.concentration.top_holdings.map((holding) => (
                                    <div key={holding.ticker} className="flex items-center justify-between text-sm">
                                        <span className="font-semibold">{holding.ticker}</span>
                                        <span className="font-mono text-muted-foreground">
                                            {formatPct(holding.weight)} · {formatCurrency(holding.market_value)}
                                        </span>
                                    </div>
                                ))}
                            </div>
                        </div>

                        <div className="rounded-lg border border-border bg-muted/20 p-4">
                            <h3 className="text-xs font-semibold uppercase tracking-wider text-muted-foreground mb-3">
                                Risk Summary
                            </h3>
                            <div className="space-y-2 text-sm">
                                <p>Portfolio Value: <span className="font-mono">{formatCurrency(activeRisk.portfolio_value)}</span></p>
                                <p>Holdings Count: <span className="font-mono">{activeRisk.holdings_count}</span></p>
                                <p>Sharpe Ratio: <span className="font-mono">{formatRatio(activeRisk.risk.sharpe_ratio, 2)}</span></p>
                                <p>Daily CVaR (95%): <span className="font-mono">{formatPct(activeRisk.risk.daily_cvar_95)}</span></p>
                            </div>
                        </div>
                    </div>

                    {activeRisk.correlation.tickers.length > 0 && (
                        <div className="rounded-lg border border-border bg-muted/20 p-4">
                            <h3 className="text-xs font-semibold uppercase tracking-wider text-muted-foreground mb-3">
                                Correlation Matrix
                            </h3>
                            <div className="overflow-x-auto">
                                <table className="w-full text-xs">
                                    <thead>
                                        <tr>
                                            <th className="px-2 py-1 text-left text-muted-foreground whitespace-nowrap">Ticker</th>
                                            {activeRisk.correlation.tickers.map((ticker) => (
                                                <th key={ticker} className="px-2 py-1 text-right text-muted-foreground whitespace-nowrap">{ticker}</th>
                                            ))}
                                        </tr>
                                    </thead>
                                    <tbody>
                                        {activeRisk.correlation.matrix.map((row, i) => (
                                            <tr key={activeRisk.correlation.tickers[i]} className="border-t border-border/60">
                                                <td className="px-2 py-1 font-semibold whitespace-nowrap">{activeRisk.correlation.tickers[i]}</td>
                                                {row.map((value, j) => (
                                                    <td
                                                        key={`${i}-${j}`}
                                                        className={`px-2 py-1 text-right whitespace-nowrap font-mono ${value > 0.6
                                                            ? "text-red-500"
                                                            : value < -0.2
                                                                ? "text-emerald-500"
                                                                : "text-foreground"
                                                            }`}
                                                    >
                                                        {value.toFixed(2)}
                                                    </td>
                                                ))}
                                            </tr>
                                        ))}
                                    </tbody>
                                </table>
                            </div>
                        </div>
                    )}
                </>
            )}

            <InvestmentPolicyWizard sandboxEnabled={sandboxEnabled} sandboxId={sandboxId} />

            <div className="rounded-lg border border-border bg-muted/20 p-4 space-y-4">
                <h3 className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                    Long-Term Calculator
                </h3>
                <p className="text-xs text-muted-foreground">
                    Estimate projected value with monthly contributions and a fixed annual return assumption.
                </p>

                <div className="grid gap-3 sm:grid-cols-3">
                    <label className="space-y-1">
                        <span className="text-[11px] font-medium uppercase tracking-wider text-muted-foreground">Starting Amount</span>
                        <input
                            type="number"
                            min="0"
                            step="0.01"
                            value={startingAmount}
                            onChange={(e) => setStartingAmount(e.target.value)}
                            className="w-full rounded-md border border-border bg-background px-3 py-2 text-sm"
                        />
                    </label>

                    <label className="space-y-1">
                        <span className="text-[11px] font-medium uppercase tracking-wider text-muted-foreground">Monthly Contribution</span>
                        <input
                            type="number"
                            min="0"
                            step="0.01"
                            value={monthlyContribution}
                            onChange={(e) => setMonthlyContribution(e.target.value)}
                            className="w-full rounded-md border border-border bg-background px-3 py-2 text-sm"
                        />
                    </label>

                    <label className="space-y-1">
                        <span className="text-[11px] font-medium uppercase tracking-wider text-muted-foreground">Expected Annual Return (%)</span>
                        <input
                            type="number"
                            min="-95"
                            max="100"
                            step="0.1"
                            value={expectedAnnualReturn}
                            onChange={(e) => setExpectedAnnualReturn(e.target.value)}
                            className="w-full rounded-md border border-border bg-background px-3 py-2 text-sm"
                        />
                    </label>
                </div>

                <div className="overflow-x-auto">
                    <table className="w-full text-sm">
                        <thead>
                            <tr className="border-b border-border/70 text-left text-xs uppercase tracking-wider text-muted-foreground">
                                <th className="px-2 py-2">Horizon</th>
                                <th className="px-2 py-2 text-right">Projected Value</th>
                                <th className="px-2 py-2 text-right">Total Contributed</th>
                                <th className="px-2 py-2 text-right">Estimated Gain</th>
                            </tr>
                        </thead>
                        <tbody>
                            {longTermRows.map((row) => (
                                <tr key={row.years} className="border-b border-border/50 last:border-b-0">
                                    <td className="px-2 py-2 font-semibold">{row.years} years</td>
                                    <td className="px-2 py-2 text-right font-mono">{formatCurrency(row.futureValue)}</td>
                                    <td className="px-2 py-2 text-right font-mono">{formatCurrency(row.totalContributed)}</td>
                                    <td className={`px-2 py-2 text-right font-mono ${row.estimatedGain >= 0 ? "text-emerald-500" : "text-red-500"}`}>
                                        {formatCurrency(row.estimatedGain)}
                                    </td>
                                </tr>
                            ))}
                        </tbody>
                    </table>
                </div>

                <p className="text-[11px] text-muted-foreground">
                    This is a simplified projection using monthly compounding and constant return; real markets will vary.
                </p>
            </div>
        </div>
    );
}

function MetricCard({ label, value }: { label: string; value: string }) {
    return (
        <div className="rounded-lg border border-border bg-muted/20 p-3">
            <p className="text-[11px] font-medium uppercase tracking-wider text-muted-foreground">{label}</p>
            <p className="mt-1 truncate text-lg lg:text-xl font-bold tracking-tight" title={value}>{value}</p>
        </div>
    );
}
