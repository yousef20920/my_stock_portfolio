"use client";

import React, { createContext, useContext, useState, ReactNode } from "react";

type Currency = "USD" | "CAD";

interface CurrencyContextType {
    currency: Currency;
    setCurrency: (currency: Currency) => void;
    exchangeRate: number; // 1 USD = X CAD
    formatCurrency: (val: number | null | undefined, forceUSD?: boolean) => string;
    convertValue: (val: number | null | undefined) => number | null;
}

const CurrencyContext = createContext<CurrencyContextType | undefined>(undefined);

// Approximate static exchange rate. In a full production app, this could be fetched from an API.
const USD_TO_CAD_RATE = 1.40;

export function CurrencyProvider({ children }: { children: ReactNode }) {
    const [currency, setCurrency] = useState<Currency>("USD");

    const convertValue = (val: number | null | undefined): number | null => {
        if (val == null) return null;
        return currency === "CAD" ? val * USD_TO_CAD_RATE : val;
    };

    const formatCurrency = (val: number | null | undefined, forceUSD: boolean = false): string => {
        if (val == null) return "—";

        // If not forcing USD, apply the selected currency conversion
        const targetVal = forceUSD ? val : convertValue(val)!;
        const targetCurrency = forceUSD ? "USD" : currency;

        // We can use Intl.NumberFormat to elegantly handle currency prefixes
        return new Intl.NumberFormat("en-US", {
            style: "currency",
            currency: targetCurrency,
            minimumFractionDigits: 2,
            maximumFractionDigits: 2,
        }).format(targetVal);
    };

    return (
        <CurrencyContext.Provider value={{ currency, setCurrency, exchangeRate: USD_TO_CAD_RATE, formatCurrency, convertValue }}>
            {children}
        </CurrencyContext.Provider>
    );
}

export function useCurrency() {
    const context = useContext(CurrencyContext);
    if (context === undefined) {
        throw new Error("useCurrency must be used within a CurrencyProvider");
    }
    return context;
}
