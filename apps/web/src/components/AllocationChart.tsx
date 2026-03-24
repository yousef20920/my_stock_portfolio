"use client";

import { Holding } from "@/lib/api";
import { PieChart, Pie, Cell, ResponsiveContainer, Tooltip } from "recharts";
import { useCurrency } from "@/components/CurrencyProvider";

interface AllocationChartProps {
    holdings: Holding[];
}

const COLORS = [
    "hsl(221, 83%, 53%)",  // blue
    "hsl(142, 71%, 45%)",  // green
    "hsl(262, 83%, 58%)",  // purple
    "hsl(25, 95%, 53%)",   // orange
    "hsl(348, 83%, 47%)",  // red
    "hsl(187, 72%, 43%)",  // teal
    "hsl(45, 93%, 47%)",   // amber
    "hsl(330, 81%, 60%)",  // pink
];

export default function AllocationChart({ holdings }: AllocationChartProps) {
    if (holdings.length === 0) return null;

    const data = holdings.map((h) => ({
        name: h.ticker,
        value: h.cost_basis || h.quantity * h.avg_cost,
    }));

    const total = data.reduce((sum, d) => sum + d.value, 0);

    const { formatCurrency } = useCurrency();

    return (
        <div className="flex flex-col items-center gap-4">
            <ResponsiveContainer width="100%" height={260}>
                <PieChart>
                    <Pie
                        data={data}
                        cx="50%"
                        cy="50%"
                        innerRadius={65}
                        outerRadius={110}
                        paddingAngle={3}
                        dataKey="value"
                        stroke="none"
                    >
                        {data.map((_, i) => (
                            <Cell key={`cell-${i}`} fill={COLORS[i % COLORS.length]} />
                        ))}
                    </Pie>
                    <Tooltip
                        formatter={(value: any) => formatCurrency(Number(value))}
                        contentStyle={{
                            borderRadius: "0.75rem",
                            border: "1px solid hsl(0 0% 89%)",
                            boxShadow: "0 4px 12px rgba(0,0,0,.08)",
                            fontSize: "0.85rem",
                        }}
                    />
                </PieChart>
            </ResponsiveContainer>

            {/* Legend */}
            <div className="flex flex-wrap justify-center gap-x-4 gap-y-2 text-sm">
                {data.map((d, i) => (
                    <div key={d.name} className="flex items-center gap-1.5">
                        <span
                            className="inline-block h-3 w-3 rounded-full"
                            style={{ backgroundColor: COLORS[i % COLORS.length] }}
                        />
                        <span className="font-medium">{d.name}</span>
                        <span className="text-muted-foreground">
                            {total > 0 ? `${((d.value / total) * 100).toFixed(1)}%` : "—"}
                        </span>
                    </div>
                ))}
            </div>
        </div>
    );
}
