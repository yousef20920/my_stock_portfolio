"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import {
    AreaChart,
    Area,
    Bar,
    BarChart,
    CartesianGrid,
    ResponsiveContainer,
    Scatter,
    ScatterChart,
    Tooltip,
    XAxis,
    YAxis,
} from "recharts";
import {
    InvestmentPolicyRequest,
    InvestmentPolicyResponse,
} from "@/lib/api";
import { runInvestmentPolicy } from "@/lib/api";
import { useCurrency } from "@/components/CurrencyProvider";

interface InvestmentPolicyWizardProps {
    sandboxEnabled: boolean;
    sandboxId: string | null;
}

export default function InvestmentPolicyWizard({
    sandboxEnabled,
    sandboxId,
}: InvestmentPolicyWizardProps) {
    const { formatCurrency } = useCurrency();

    const [loading, setLoading] = useState(false);
    const [error, setError] = useState("");
    const [result, setResult] = useState<InvestmentPolicyResponse | null>(null);

    // Params
    const [useSectorGroups, setUseSectorGroups] = useState(true);
    const [maxWeightPct, setMaxWeightPct] = useState("35");
    const [cryptoCapPct, setCryptoCapPct] = useState("25");
    const [anchorStrengthPct, setAnchorStrengthPct] = useState("50");
    const [kellyFractionPct, setKellyFractionPct] = useState("50");
    const [mcDays, setMcDays] = useState("252");
    const [mcSimulations, setMcSimulations] = useState("2000");

    const parseNum = (v: string, fallback: number) => {
        const n = Number(v);
        return Number.isFinite(n) ? n : fallback;
    };

    const runPipeline = useCallback(async () => {
        setLoading(true);
        setError("");
        try {
            const req: InvestmentPolicyRequest = {
                use_sector_groups: useSectorGroups,
                max_weight: Math.max(0.05, Math.min(1, parseNum(maxWeightPct, 35) / 100)),
                crypto_max_weight: Math.max(0, Math.min(1, parseNum(cryptoCapPct, 25) / 100)),
                anchor_strength: Math.max(0, Math.min(1, parseNum(anchorStrengthPct, 50) / 100)),
                kelly_fraction: Math.max(0.1, Math.min(1, parseNum(kellyFractionPct, 50) / 100)),
                mc_days: Math.max(30, Math.min(2520, parseNum(mcDays, 252))),
                mc_simulations: Math.max(200, Math.min(10000, parseNum(mcSimulations, 2000))),
            };
            if (sandboxEnabled && sandboxId) {
                req.is_sandbox = true;
                req.sandbox_id = sandboxId;
            }
            const data = await runInvestmentPolicy(req);
            setResult(data);
        } catch {
            setError("Failed to run Investment Policy pipeline.");
        } finally {
            setLoading(false);
        }
    }, [useSectorGroups, maxWeightPct, cryptoCapPct, anchorStrengthPct, kellyFractionPct, mcDays, mcSimulations, sandboxEnabled, sandboxId]);

    // Auto-load on mount with defaults
    const hasAutoRun = useRef(false);
    useEffect(() => {
        if (hasAutoRun.current) return;
        hasAutoRun.current = true;
        runPipeline();
    }, [runPipeline]);

    const verdictColor = (verdict: string) => {
        if (verdict === "conservative") return "text-emerald-400 border-emerald-500/30 bg-emerald-500/10";
        if (verdict === "moderate") return "text-amber-400 border-amber-500/30 bg-amber-500/10";
        if (verdict === "aggressive") return "text-red-400 border-red-500/30 bg-red-500/10";
        return "text-muted-foreground border-border bg-muted/20";
    };

    return (
        <div className="space-y-6">

            {/* ─── Controls & Run ─── */}
            <div className="rounded-lg border border-indigo-500/20 bg-indigo-500/5 p-4 space-y-4">
                <div>
                    <h3 className="text-xs font-semibold uppercase tracking-wider text-indigo-400">
                        Unified Investment Policy
                    </h3>
                    <p className="mt-1 text-xs text-muted-foreground leading-relaxed">
                        This runs a 4-step quant workflow on your portfolio. It figures out how to balance your holdings so no single crash wipes you out (Risk Parity),
                        then tilts toward better returns (MVO), calculates how much capital to actually commit (Kelly), and stress-tests the whole thing with thousands of simulated market scenarios (Monte Carlo).
                    </p>
                </div>

                <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
                    <label className="space-y-1">
                        <span className="text-[10px] font-medium uppercase tracking-wider text-muted-foreground">Max Weight %</span>
                        <input type="number" min="5" max="100" step="1" value={maxWeightPct}
                            onChange={(e) => setMaxWeightPct(e.target.value)}
                            className="w-full rounded-md border border-border bg-background px-2 py-1.5 text-sm" />
                        <span className="text-[10px] text-muted-foreground/70">Cap any single holding</span>
                    </label>
                    <label className="space-y-1">
                        <span className="text-[10px] font-medium uppercase tracking-wider text-muted-foreground">Crypto Cap %</span>
                        <input type="number" min="0" max="100" step="1" value={cryptoCapPct}
                            onChange={(e) => setCryptoCapPct(e.target.value)}
                            className="w-full rounded-md border border-border bg-background px-2 py-1.5 text-sm" />
                        <span className="text-[10px] text-muted-foreground/70">Total crypto limit</span>
                    </label>
                    <label className="space-y-1">
                        <span className="text-[10px] font-medium uppercase tracking-wider text-muted-foreground">RP Anchor %</span>
                        <input type="number" min="0" max="100" step="5" value={anchorStrengthPct}
                            onChange={(e) => setAnchorStrengthPct(e.target.value)}
                            className="w-full rounded-md border border-border bg-background px-2 py-1.5 text-sm" />
                        <span className="text-[10px] text-muted-foreground/70">How closely MVO sticks to Risk Parity</span>
                    </label>
                    <label className="space-y-1">
                        <span className="text-[10px] font-medium uppercase tracking-wider text-muted-foreground">Kelly Fraction %</span>
                        <input type="number" min="10" max="100" step="5" value={kellyFractionPct}
                            onChange={(e) => setKellyFractionPct(e.target.value)}
                            className="w-full rounded-md border border-border bg-background px-2 py-1.5 text-sm" />
                        <span className="text-[10px] text-muted-foreground/70">50% = Half-Kelly (safer)</span>
                    </label>
                </div>

                <div className="flex flex-wrap items-center gap-3">
                    <label className="flex items-center gap-1.5 text-xs text-muted-foreground cursor-pointer">
                        <input type="checkbox" checked={useSectorGroups} onChange={(e) => setUseSectorGroups(e.target.checked)}
                            className="rounded border-border" />
                        Group assets by sector
                    </label>
                    <label className="flex items-center gap-1.5 text-xs text-muted-foreground">
                        Sim Days:
                        <input type="number" min="30" max="2520" value={mcDays}
                            onChange={(e) => setMcDays(e.target.value)}
                            className="w-16 rounded-md border border-border bg-background px-2 py-1 text-xs" />
                    </label>
                    <label className="flex items-center gap-1.5 text-xs text-muted-foreground">
                        Sim Count:
                        <input type="number" min="200" max="10000" step="500" value={mcSimulations}
                            onChange={(e) => setMcSimulations(e.target.value)}
                            className="w-20 rounded-md border border-border bg-background px-2 py-1 text-xs" />
                    </label>
                    <button
                        onClick={runPipeline}
                        disabled={loading}
                        className="ml-auto inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-4 py-2 text-xs font-semibold text-white transition-colors hover:bg-indigo-500 disabled:opacity-50"
                    >
                        {loading ? "Running..." : "Rerun with New Settings"}
                    </button>
                </div>

                {error && (
                    <div className="rounded-lg border border-destructive/30 bg-destructive/10 px-4 py-3 text-sm text-destructive">
                        {error}
                    </div>
                )}
            </div>

            {/* ─── Overall Verdict ─── */}
            {result && (
                <div className={`rounded-lg border px-4 py-3 ${verdictColor(result.pipeline_summary.verdict)}`}>
                    <p className="text-sm">
                        <span className="font-bold capitalize">{result.pipeline_summary.verdict} Risk Profile</span>
                        {" \u2014 "}
                        {result.pipeline_summary.message}
                    </p>
                    {result.warning && (
                        <p className="mt-1 text-xs opacity-80">{result.warning}</p>
                    )}
                </div>
            )}

            {/* ─── Step 1: Risk Parity ─── */}
            {result && (
                <RiskParitySection data={result.step_1_risk_parity} />
            )}

            {/* ─── Step 2: MVO Refinement ─── */}
            {result && (
                <MvoRefinementSection data={result.step_2_mvo_refinement} />
            )}

            {/* ─── Step 3: Kelly Criterion ─── */}
            {result && (
                <KellySection data={result.step_3_kelly} formatCurrency={formatCurrency} />
            )}

            {/* ─── Step 4: Monte Carlo Stress Test ─── */}
            {result && (
                <MonteCarloSection data={result.step_4_monte_carlo} formatCurrency={formatCurrency} />
            )}
        </div>
    );
}


/* ====================================================================== */
/* STEP 1: RISK PARITY                                                     */
/* ====================================================================== */

function RiskParitySection({ data }: { data: InvestmentPolicyResponse["step_1_risk_parity"] }) {
    const [expanded, setExpanded] = useState(true);

    return (
        <div className="rounded-lg border border-border bg-muted/20 p-4 space-y-4">
            <button onClick={() => setExpanded(!expanded)} className="flex w-full items-center justify-between text-left">
                <div>
                    <h3 className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                        <span className="mr-1.5 inline-flex h-5 w-5 items-center justify-center rounded-full bg-indigo-500/20 text-[10px] font-bold text-indigo-400">1</span>
                        Risk Parity — The Foundation
                    </h3>
                    <p className="mt-1 text-xs text-muted-foreground leading-relaxed max-w-2xl">
                        Instead of putting equal money in each holding, Risk Parity puts equal <em>risk</em> in each.
                        If crypto is 4x more volatile than energy stocks, you hold 4x less crypto. This way,
                        no single sector crash can wreck your whole portfolio.
                    </p>
                </div>
                <span className="ml-2 text-muted-foreground text-sm">{expanded ? "\u25B2" : "\u25BC"}</span>
            </button>

            {expanded && (
                <>
                    {data.warning && !data.weights.length ? (
                        <p className="text-sm text-amber-400">{data.warning}</p>
                    ) : (
                        <>
                            {/* Summary badges */}
                            <div className="flex flex-wrap items-center gap-4 text-xs">
                                <span className="rounded-md border border-border px-2 py-1 text-muted-foreground">
                                    Portfolio Volatility: <span className="font-mono font-semibold text-foreground">{data.portfolio_volatility != null ? `${(data.portfolio_volatility * 100).toFixed(1)}%` : "\u2014"}</span>
                                    <InfoTip text="How much your portfolio\u2019s value swings up and down in a year. Lower is smoother." />
                                </span>
                                <span className={`rounded-md border px-2 py-1 font-semibold ${data.equal_risk_achieved ? "border-emerald-500/30 text-emerald-400" : "border-amber-500/30 text-amber-400"}`}>
                                    {data.equal_risk_achieved ? "Equal risk achieved" : "Approximately balanced"}
                                    <InfoTip text="Ideally every asset contributes the same amount of risk. If it says \u2018approximate,\u2019 it\u2019s close but some assets are hard to perfectly balance." />
                                </span>
                            </div>

                            {/* Chart: Weight vs Risk Contribution */}
                            <div>
                                <p className="mb-2 text-[11px] text-muted-foreground">
                                    <strong>Blue bars</strong> = how much money goes into each holding. <strong>Purple bars</strong> = how much risk each contributes.
                                    When purple bars are roughly equal, your risk is balanced.
                                </p>
                                <div className="h-56">
                                    <ResponsiveContainer width="100%" height="100%">
                                        <BarChart data={data.weights.map((w) => ({
                                            ticker: w.ticker,
                                            rc: +(w.risk_contribution * 100).toFixed(2),
                                            weight: +(w.weight * 100).toFixed(2),
                                        }))} margin={{ top: 4, right: 8, bottom: 4, left: 8 }}>
                                            <CartesianGrid stroke="var(--border)" strokeDasharray="2 2" vertical={false} />
                                            <XAxis dataKey="ticker" tickLine={false} axisLine={false} />
                                            <YAxis tickLine={false} axisLine={false} unit="%" />
                                            <Tooltip
                                                contentStyle={{ backgroundColor: "var(--card)", border: "1px solid var(--border)", borderRadius: "0.75rem" }}
                                                formatter={(value: unknown, name: unknown) => [
                                                    `${value}%`,
                                                    name === "rc" ? "Risk Share" : "Money Share",
                                                ]}
                                            />
                                            <Bar dataKey="weight" fill="var(--chart-1)" radius={[4, 4, 0, 0]} name="weight" />
                                            <Bar dataKey="rc" fill="var(--chart-2)" radius={[4, 4, 0, 0]} name="rc" />
                                        </BarChart>
                                    </ResponsiveContainer>
                                </div>
                            </div>

                            {/* Detail table */}
                            <div className="overflow-x-auto">
                                <table className="w-full text-sm">
                                    <thead>
                                        <tr className="border-b border-border/70 text-left text-xs uppercase tracking-wider text-muted-foreground">
                                            <th className="px-2 py-2">Holding</th>
                                            <th className="px-2 py-2">Sector</th>
                                            <th className="px-2 py-2 text-right">
                                                Suggested Weight
                                                <InfoTip text="How much of your portfolio the algorithm recommends putting in this asset." />
                                            </th>
                                            <th className="px-2 py-2 text-right">
                                                Yearly Volatility
                                                <InfoTip text="How wildly this asset\u2019s price swings in a typical year. Higher = riskier." />
                                            </th>
                                            <th className="px-2 py-2 text-right">
                                                Risk Share
                                                <InfoTip text="What % of total portfolio risk comes from this asset. Goal: roughly equal across all." />
                                            </th>
                                        </tr>
                                    </thead>
                                    <tbody>
                                        {data.weights.map((w) => (
                                            <tr key={w.ticker} className="border-b border-border/50 last:border-b-0">
                                                <td className="px-2 py-2 font-semibold">{w.ticker}</td>
                                                <td className="px-2 py-2 text-xs text-muted-foreground">{w.sector}</td>
                                                <td className="px-2 py-2 text-right font-mono">{(w.weight * 100).toFixed(2)}%</td>
                                                <td className="px-2 py-2 text-right font-mono">{(w.annualized_volatility * 100).toFixed(1)}%</td>
                                                <td className="px-2 py-2 text-right font-mono">{(w.risk_contribution * 100).toFixed(2)}%</td>
                                            </tr>
                                        ))}
                                    </tbody>
                                </table>
                            </div>
                        </>
                    )}
                </>
            )}
        </div>
    );
}


/* ====================================================================== */
/* STEP 2: MVO REFINEMENT                                                  */
/* ====================================================================== */

function MvoRefinementSection({ data }: { data: InvestmentPolicyResponse["step_2_mvo_refinement"] }) {
    const [expanded, setExpanded] = useState(true);

    const opt = data.policy_optimal;
    const minVar = data.min_variance;
    const maxSharpe = data.max_sharpe;

    return (
        <div className="rounded-lg border border-border bg-muted/20 p-4 space-y-4">
            <button onClick={() => setExpanded(!expanded)} className="flex w-full items-center justify-between text-left">
                <div>
                    <h3 className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                        <span className="mr-1.5 inline-flex h-5 w-5 items-center justify-center rounded-full bg-indigo-500/20 text-[10px] font-bold text-indigo-400">2</span>
                        MVO Refinement — Tilt for Profit
                    </h3>
                    <p className="mt-1 text-xs text-muted-foreground leading-relaxed max-w-2xl">
                        Mean-Variance Optimization takes the balanced Risk Parity weights and &ldquo;tilts&rdquo; them toward better returns.
                        It looks at how your assets move together (correlations) and finds weight adjustments that improve your
                        expected return without adding unnecessary risk. Think of it as fine-tuning the engine.
                    </p>
                </div>
                <span className="ml-2 text-muted-foreground text-sm">{expanded ? "\u25B2" : "\u25BC"}</span>
            </button>

            {expanded && (
                <>
                    {data.warning && !opt ? (
                        <p className="text-sm text-amber-400">{data.warning}</p>
                    ) : (
                        <>
                            {/* Three portfolio options */}
                            <div>
                                <p className="mb-2 text-[11px] text-muted-foreground">
                                    The optimizer found three portfolio options. <strong>Policy Optimal</strong> balances the best of both worlds &mdash;
                                    it stays close to your Risk Parity foundation while reaching for better returns.
                                </p>
                                <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                                    <PortfolioOptionCard
                                        label="Policy Optimal"
                                        subtitle="Best risk-adjusted mix anchored to Risk Parity"
                                        data={opt}
                                        colorClass="border-indigo-500/30 bg-indigo-500/5"
                                        labelColor="text-indigo-400"
                                        recommended
                                    />
                                    <PortfolioOptionCard
                                        label="Min Variance"
                                        subtitle="Smoothest ride \u2014 lowest ups and downs"
                                        data={minVar}
                                        colorClass="border-cyan-500/30 bg-cyan-500/5"
                                        labelColor="text-cyan-400"
                                    />
                                    <PortfolioOptionCard
                                        label="Max Sharpe"
                                        subtitle="Best return per unit of risk taken"
                                        data={maxSharpe}
                                        colorClass="border-emerald-500/30 bg-emerald-500/5"
                                        labelColor="text-emerald-400"
                                    />
                                </div>
                            </div>

                            {/* Efficient frontier chart */}
                            {data.efficient_frontier.length > 0 && (
                                <div>
                                    <p className="mb-2 text-[11px] text-muted-foreground">
                                        <strong>Efficient Frontier:</strong> each dot is a possible portfolio. The curve shows the best return you can get for each level of risk.
                                        Portfolios below this curve are &ldquo;leaving money on the table.&rdquo;
                                    </p>
                                    <div className="h-52">
                                        <ResponsiveContainer width="100%" height="100%">
                                            <ScatterChart>
                                                <CartesianGrid stroke="var(--border)" strokeDasharray="2 2" vertical={false} />
                                                <XAxis
                                                    dataKey="annual_volatility" type="number"
                                                    tickLine={false} axisLine={false}
                                                    tickFormatter={(v: number) => `${(v * 100).toFixed(1)}%`}
                                                />
                                                <YAxis
                                                    dataKey="annual_return" type="number"
                                                    tickLine={false} axisLine={false}
                                                    tickFormatter={(v: number) => `${(v * 100).toFixed(1)}%`}
                                                />
                                                <Tooltip
                                                    formatter={(value: unknown) => `${(Number(value || 0) * 100).toFixed(2)}%`}
                                                    contentStyle={{ backgroundColor: "var(--card)", border: "1px solid var(--border)", borderRadius: "0.75rem" }}
                                                />
                                                <Scatter name="Frontier" data={data.efficient_frontier} fill="var(--chart-1)" />
                                                {opt && (
                                                    <Scatter
                                                        name="Policy Optimal"
                                                        data={[{ annual_volatility: opt.annual_volatility, annual_return: opt.expected_annual_return }]}
                                                        fill="var(--chart-3)"
                                                    />
                                                )}
                                            </ScatterChart>
                                        </ResponsiveContainer>
                                    </div>
                                </div>
                            )}

                            {/* Weights comparison table */}
                            {opt?.weights && (
                                <div>
                                    <p className="mb-2 text-[11px] text-muted-foreground">
                                        How the Policy Optimal portfolio compares to your current weights and the Risk Parity suggestion.
                                        Green deltas mean the optimizer wants <em>more</em> of that asset; red means <em>less</em>.
                                    </p>
                                    <div className="overflow-x-auto">
                                        <table className="w-full text-sm">
                                            <thead>
                                                <tr className="border-b border-border/70 text-left text-xs uppercase tracking-wider text-muted-foreground">
                                                    <th className="px-2 py-2">Holding</th>
                                                    <th className="px-2 py-2 text-right">
                                                        You Now
                                                        <InfoTip text="Your current portfolio weight based on market values." />
                                                    </th>
                                                    <th className="px-2 py-2 text-right">
                                                        Risk Parity
                                                        <InfoTip text="The equal-risk weight from Step 1." />
                                                    </th>
                                                    <th className="px-2 py-2 text-right">
                                                        Recommended
                                                        <InfoTip text="The final optimized weight that balances risk parity with return potential." />
                                                    </th>
                                                    <th className="px-2 py-2 text-right">
                                                        Change
                                                        <InfoTip text="Difference between the recommended weight and the Risk Parity base." />
                                                    </th>
                                                </tr>
                                            </thead>
                                            <tbody>
                                                {opt.weights.map((w) => (
                                                    <tr key={w.ticker} className="border-b border-border/50 last:border-b-0">
                                                        <td className="px-2 py-2 font-semibold">{w.ticker}</td>
                                                        <td className="px-2 py-2 text-right font-mono text-muted-foreground">{(w.current_weight * 100).toFixed(2)}%</td>
                                                        <td className="px-2 py-2 text-right font-mono">{(w.rp_weight * 100).toFixed(2)}%</td>
                                                        <td className="px-2 py-2 text-right font-mono font-semibold">{(w.weight * 100).toFixed(2)}%</td>
                                                        <td className={`px-2 py-2 text-right font-mono ${w.delta_from_rp >= 0 ? "text-emerald-400" : "text-red-400"}`}>
                                                            {w.delta_from_rp >= 0 ? "+" : ""}{(w.delta_from_rp * 100).toFixed(2)}%
                                                        </td>
                                                    </tr>
                                                ))}
                                            </tbody>
                                        </table>
                                    </div>
                                </div>
                            )}

                            <p className="text-[11px] text-muted-foreground">
                                Based on {data.sample_count.toLocaleString()} random portfolio combinations tested.
                            </p>
                        </>
                    )}
                </>
            )}
        </div>
    );
}


/* ====================================================================== */
/* STEP 3: KELLY CRITERION                                                 */
/* ====================================================================== */

function KellySection({ data, formatCurrency }: { data: InvestmentPolicyResponse["step_3_kelly"]; formatCurrency: (v: number) => string }) {
    const [expanded, setExpanded] = useState(true);

    const kellyFullPct = data.kelly_full != null ? (data.kelly_full * 100) : null;
    const isAggressive = kellyFullPct != null && kellyFullPct > 100;

    return (
        <div className="rounded-lg border border-border bg-muted/20 p-4 space-y-4">
            <button onClick={() => setExpanded(!expanded)} className="flex w-full items-center justify-between text-left">
                <div>
                    <h3 className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                        <span className="mr-1.5 inline-flex h-5 w-5 items-center justify-center rounded-full bg-indigo-500/20 text-[10px] font-bold text-indigo-400">3</span>
                        Kelly Criterion — How Much to Bet
                    </h3>
                    <p className="mt-1 text-xs text-muted-foreground leading-relaxed max-w-2xl">
                        You&apos;ve got the perfect portfolio mix. Now, how much of your money should you actually put in?
                        The Kelly Criterion is a formula from gambling theory that calculates the mathematically optimal bet size
                        based on your &ldquo;edge&rdquo; (how often you win vs. lose, and by how much).
                        Most pros use <strong>Half-Kelly</strong> (50%) because full Kelly is extremely aggressive.
                    </p>
                </div>
                <span className="ml-2 text-muted-foreground text-sm">{expanded ? "\u25B2" : "\u25BC"}</span>
            </button>

            {expanded && (
                <>
                    {data.warning && data.kelly_full == null ? (
                        <p className="text-sm text-amber-400">{data.warning}</p>
                    ) : (
                        <>
                            {isAggressive && (
                                <div className="rounded-lg border border-red-500/30 bg-red-500/10 px-4 py-3 text-sm text-red-400">
                                    <strong>Warning:</strong> Full Kelly says to invest {kellyFullPct?.toFixed(0)}% of your capital &mdash; that&apos;s extremely aggressive.
                                    One bad stretch could force you to sell at the worst possible time. This is why we use fractional Kelly below.
                                </div>
                            )}

                            {/* Main metrics */}
                            <div>
                                <p className="mb-2 text-[11px] text-muted-foreground">
                                    <strong>Key numbers</strong> derived from your portfolio&apos;s daily performance over the past year.
                                </p>
                                <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                                    <StatCard
                                        label="Full Kelly"
                                        value={kellyFullPct != null ? `${kellyFullPct.toFixed(1)}%` : "\u2014"}
                                        tooltip="The raw math says to invest this much. It maximizes long-term growth but is very volatile."
                                    />
                                    <StatCard
                                        label={`${(data.kelly_fraction_used * 100).toFixed(0)}%-Kelly (Recommended)`}
                                        value={data.recommended_allocation_pct != null ? `${data.recommended_allocation_pct}%` : "\u2014"}
                                        tooltip="A safer bet size that still captures most of the growth with much less risk of ruin."
                                        highlight
                                    />
                                    <StatCard
                                        label="Daily Win Rate"
                                        value={data.win_rate != null ? `${(data.win_rate * 100).toFixed(1)}%` : "\u2014"}
                                        tooltip="What percentage of trading days your portfolio went up. Above 50% means it goes up more often than down."
                                    />
                                    <StatCard
                                        label="Win / Loss Ratio"
                                        value={data.win_loss_ratio != null ? `${data.win_loss_ratio.toFixed(2)}x` : "\u2014"}
                                        tooltip="When you win, you win this many times more than when you lose. Above 1.0x means your average win is bigger than your average loss."
                                    />
                                </div>
                            </div>

                            <div className="grid grid-cols-2 sm:grid-cols-3 gap-3">
                                <StatCard
                                    label="Average Daily Win"
                                    value={data.avg_win != null ? `+${(data.avg_win * 100).toFixed(3)}%` : "\u2014"}
                                    tooltip="On days your portfolio goes up, it gains this much on average."
                                />
                                <StatCard
                                    label="Average Daily Loss"
                                    value={data.avg_loss != null ? `-${(data.avg_loss * 100).toFixed(3)}%` : "\u2014"}
                                    tooltip="On days your portfolio goes down, it drops this much on average."
                                />
                                <StatCard
                                    label="Recommended $ to Invest"
                                    value={data.recommended_dollar_amount != null ? formatCurrency(data.recommended_dollar_amount) : "\u2014"}
                                    tooltip="Based on your portfolio value and the Kelly fraction, this is how much capital the math suggests committing."
                                    highlight
                                />
                            </div>

                            {/* Visual gauge */}
                            {data.kelly_final != null && (
                                <div className="space-y-1.5">
                                    <p className="text-[10px] uppercase tracking-wider text-muted-foreground">
                                        Capital Allocation Gauge
                                    </p>
                                    <div className="relative h-7 w-full overflow-hidden rounded-full bg-muted/30">
                                        <div
                                            className="absolute left-0 top-0 h-full rounded-full transition-all duration-500"
                                            style={{ width: `${Math.min(data.kelly_final * 100, 100)}%`, background: "var(--chart-1)", opacity: 0.6 }}
                                        />
                                        {data.kelly_full != null && data.kelly_full > 0 && (
                                            <div
                                                className="absolute top-0 h-full w-0.5 bg-red-400/80"
                                                style={{ left: `${Math.min(data.kelly_full * 100, 100)}%` }}
                                            />
                                        )}
                                        <span className="absolute inset-0 flex items-center justify-center text-[11px] font-bold text-foreground">
                                            {data.recommended_allocation_pct}% of your capital
                                        </span>
                                    </div>
                                    <div className="flex justify-between text-[10px] text-muted-foreground">
                                        <span>0% (all cash)</span>
                                        <span className="text-red-400">Full Kelly</span>
                                        <span>100% (all in)</span>
                                    </div>
                                </div>
                            )}
                        </>
                    )}
                </>
            )}
        </div>
    );
}


/* ====================================================================== */
/* STEP 4: MONTE CARLO STRESS TEST                                         */
/* ====================================================================== */

function MonteCarloSection({ data, formatCurrency }: { data: InvestmentPolicyResponse["step_4_monte_carlo"]; formatCurrency: (v: number) => string }) {
    const [expanded, setExpanded] = useState(true);

    const s = data.summary;
    const dd95 = s.max_drawdown_p95 != null ? Math.abs(s.max_drawdown_p95) : null;
    const ddColor = dd95 != null ? (dd95 > 0.4 ? "text-red-400" : dd95 > 0.2 ? "text-amber-400" : "text-emerald-400") : "";

    return (
        <div className="rounded-lg border border-border bg-muted/20 p-4 space-y-4">
            <button onClick={() => setExpanded(!expanded)} className="flex w-full items-center justify-between text-left">
                <div>
                    <h3 className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                        <span className="mr-1.5 inline-flex h-5 w-5 items-center justify-center rounded-full bg-indigo-500/20 text-[10px] font-bold text-indigo-400">4</span>
                        Monte Carlo Stress Test — Crash Testing
                    </h3>
                    <p className="mt-1 text-xs text-muted-foreground leading-relaxed max-w-2xl">
                        This takes the Kelly-sized portfolio from Step 3 and runs {data.simulations.toLocaleString()} simulated market scenarios
                        over {data.days} trading days. It&apos;s like crash-testing a car &mdash; we want to know the worst that could happen
                        before you actually drive it. The key number is the <strong>maximum drawdown</strong>: the biggest peak-to-trough drop
                        you might experience.
                    </p>
                </div>
                <span className="ml-2 text-muted-foreground text-sm">{expanded ? "\u25B2" : "\u25BC"}</span>
            </button>

            {expanded && (
                <>
                    {data.warning && !data.path_band.length ? (
                        <p className="text-sm text-amber-400">{data.warning}</p>
                    ) : (
                        <>
                            {/* Outcome summary */}
                            <div>
                                <p className="mb-2 text-[11px] text-muted-foreground">
                                    <strong>Where does your money end up?</strong> After {data.days} trading days across all simulations:
                                </p>
                                <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                                    <StatCard
                                        label="Capital Committed"
                                        value={formatCurrency(data.committed_value)}
                                        tooltip="The dollar amount you\u2019re investing based on the Kelly sizing from Step 3."
                                    />
                                    <StatCard
                                        label="Expected Value"
                                        value={s.expected_final_value != null ? formatCurrency(s.expected_final_value) : "\u2014"}
                                        tooltip="The average ending value across all simulations. This is what you\u2019d expect \u2018on average\u2019 but individual outcomes will vary."
                                    />
                                    <StatCard
                                        label="Best Case (Top 5%)"
                                        value={s.p95_final_value != null ? formatCurrency(s.p95_final_value) : "\u2014"}
                                        tooltip="In the luckiest 5% of simulations, your portfolio reaches at least this much."
                                    />
                                    <StatCard
                                        label="Worst Case (Bottom 5%)"
                                        value={s.p5_final_value != null ? formatCurrency(s.p5_final_value) : "\u2014"}
                                        tooltip="In the unluckiest 5% of simulations, your portfolio drops to this. Ask yourself: could you handle this?"
                                    />
                                </div>
                            </div>

                            {/* Drawdown analysis */}
                            <div>
                                <p className="mb-2 text-[11px] text-muted-foreground">
                                    <strong>How bad could a crash get?</strong> A &ldquo;drawdown&rdquo; is when your portfolio drops from its peak.
                                    If you know you&apos;d panic and sell at a 30% drop, and there&apos;s a 15% chance of that happening, you may want to adjust.
                                </p>
                                <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                                    <StatCard
                                        label="Chance of Any Loss"
                                        value={s.probability_of_loss != null ? `${(s.probability_of_loss * 100).toFixed(1)}%` : "\u2014"}
                                        tooltip="In how many simulations did you end up with less money than you started with?"
                                    />
                                    <StatCard
                                        label="Worst Drawdown (95th %ile)"
                                        value={dd95 != null ? `${(dd95 * 100).toFixed(1)}%` : "\u2014"}
                                        className={ddColor}
                                        tooltip="In 95% of simulations the maximum peak-to-trough drop stayed within this number. It\u2019s the \u2018realistic worst case.\u2019"
                                    />
                                    <StatCard
                                        label="Chance of 20%+ Drop"
                                        value={s.probability_drawdown_20pct != null ? `${(s.probability_drawdown_20pct * 100).toFixed(1)}%` : "\u2014"}
                                        tooltip="The probability that at some point during the period, your portfolio drops 20% or more from its peak."
                                    />
                                    <StatCard
                                        label="Chance of 30%+ Drop"
                                        value={s.probability_drawdown_30pct != null ? `${(s.probability_drawdown_30pct * 100).toFixed(1)}%` : "\u2014"}
                                        tooltip="The probability of a 30%+ drawdown. If this is above 10%, consider reducing risk in Step 1."
                                    />
                                </div>
                            </div>

                            {/* Path band chart */}
                            {data.path_band.length > 0 && (
                                <div>
                                    <p className="mb-2 text-[11px] text-muted-foreground">
                                        <strong>Simulation fan chart:</strong> the solid line is the median outcome, and the shaded band shows the range between the 10th and 90th percentile.
                                        Most of the time, your portfolio will stay inside this band.
                                    </p>
                                    <ResponsiveContainer width="100%" height={280}>
                                        <AreaChart data={data.path_band}>
                                            <CartesianGrid stroke="var(--border)" strokeDasharray="2 2" vertical={false} />
                                            <XAxis dataKey="day" tickLine={false} axisLine={false} />
                                            <YAxis tickFormatter={(v: number) => formatCurrency(v)} tickLine={false} axisLine={false} width={95} />
                                            <Tooltip
                                                formatter={(value: unknown) => formatCurrency(Number(value || 0))}
                                                contentStyle={{ backgroundColor: "var(--card)", border: "1px solid var(--border)", borderRadius: "0.75rem" }}
                                            />
                                            <Area type="monotone" dataKey="p90" stroke="var(--chart-1)" fill="var(--chart-1)" fillOpacity={0.12} />
                                            <Area type="monotone" dataKey="p10" stroke="var(--chart-1)" fill="var(--card)" fillOpacity={1} />
                                            <Area type="monotone" dataKey="p50" stroke="var(--chart-2)" fill="none" />
                                        </AreaChart>
                                    </ResponsiveContainer>
                                </div>
                            )}

                            <p className="text-[11px] text-muted-foreground">
                                If these numbers feel too risky, go back and increase the RP Anchor % (stay closer to equal risk) or lower the Kelly Fraction (commit less capital).
                            </p>
                        </>
                    )}
                </>
            )}
        </div>
    );
}


/* ====================================================================== */
/* SHARED COMPONENTS                                                       */
/* ====================================================================== */

function StatCard({ label, value, highlight, className, tooltip }: {
    label: string;
    value: string;
    highlight?: boolean;
    className?: string;
    tooltip?: string;
}) {
    return (
        <div className={`rounded-lg border p-3 ${highlight ? "border-indigo-500/30 bg-indigo-500/5" : "border-border bg-muted/20"}`}>
            <p className="text-[10px] font-medium uppercase tracking-wider text-muted-foreground">
                {label}
                {tooltip && <InfoTip text={tooltip} />}
            </p>
            <p className={`mt-1 truncate text-lg font-bold tracking-tight ${className || ""}`} title={value}>{value}</p>
        </div>
    );
}

function PortfolioOptionCard({ label, subtitle, data, colorClass, labelColor, recommended }: {
    label: string;
    subtitle: string;
    data: InvestmentPolicyResponse["step_2_mvo_refinement"]["policy_optimal"];
    colorClass: string;
    labelColor: string;
    recommended?: boolean;
}) {
    return (
        <div className={`rounded-lg border p-3 space-y-1.5 ${colorClass}`}>
            <div className="flex items-center gap-1.5">
                <p className={`text-[10px] font-semibold uppercase tracking-wider ${labelColor}`}>{label}</p>
                {recommended && (
                    <span className="rounded-full bg-indigo-500/20 px-1.5 py-0.5 text-[9px] font-bold text-indigo-400">PICK</span>
                )}
            </div>
            <p className="text-[10px] text-muted-foreground">{subtitle}</p>
            <div className="space-y-0.5 text-sm font-mono">
                <p>
                    Expected Return: <span className="font-bold">{data ? `${(data.expected_annual_return * 100).toFixed(2)}%` : "\u2014"}</span>
                    <InfoTip text="The annualized return this portfolio would be expected to produce based on historical data." />
                </p>
                <p>
                    Risk (Volatility): <span className="font-bold">{data ? `${(data.annual_volatility * 100).toFixed(2)}%` : "\u2014"}</span>
                    <InfoTip text="How much the portfolio\u2019s value would swing up and down in a year." />
                </p>
                <p>
                    Sharpe Ratio: <span className="font-bold">{data?.sharpe_ratio != null ? data.sharpe_ratio.toFixed(3) : "\u2014"}</span>
                    <InfoTip text="Return per unit of risk. Higher is better. Above 1.0 is good; above 2.0 is excellent." />
                </p>
            </div>
        </div>
    );
}

function InfoTip({ text }: { text: string }) {
    return (
        <span className="relative ml-1 inline-block group cursor-help">
            <span className="inline-flex h-3.5 w-3.5 items-center justify-center rounded-full border border-muted-foreground/30 text-[8px] text-muted-foreground/70 leading-none">?</span>
            <span className="pointer-events-none absolute bottom-full left-1/2 z-50 mb-1.5 w-52 -translate-x-1/2 rounded-lg border border-border bg-popover px-3 py-2 text-[11px] leading-relaxed text-popover-foreground shadow-lg opacity-0 transition-opacity group-hover:opacity-100">
                {text}
            </span>
        </span>
    );
}
