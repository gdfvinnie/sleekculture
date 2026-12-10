"use strict";
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
} from "react";
import { COUNTRIES, DEFAULT_COUNTRY } from "@/data/countries";
import { getStoredCountry, storeCountry } from "@/lib/countryStorage";

const CountryContext = createContext(void 0);

/* Bundled USD→currency rates. Only used for the first paint and when the
   backend (and therefore the live rate feed) is unreachable — e.g. the static
   demo build. The backend always recomputes with its own live rates, so a
   stale bundled number can never affect what is actually charged. */
const FALLBACK_RATES = {
  USD: 1,
  NGN: 1550,
  GBP: 0.79,
  EUR: 0.92,
  GHS: 15.2,
  ZAR: 18.3,
  KES: 129,
  CAD: 1.37,
  AUD: 1.52,
  JPY: 157,
  INR: 83.5,
  AED: 3.67,
  SGD: 1.34,
  KRW: 1380,
  MXN: 17.1,
  SEK: 10.6,
  BRL: 5.4,
};

const ZERO_DECIMAL = new Set(["NGN", "JPY", "KRW", "KES", "INR", "CLP", "VND"]);

/* One shared request per page load. Kept outside the component so React's
   StrictMode double-mount (mount → unmount → mount in development) reuses the
   same promise instead of cancelling the only fetch and silently keeping the
   bundled fallback rates. */
let ratesRequest = null;
function fetchRates() {
  if (ratesRequest) return ratesRequest;
  const base = (import.meta.env.BASE_URL || "/").replace(/\/$/, "");
  ratesRequest = fetch(`${base}/api/currency/rates`, {
    headers: { Accept: "application/json" },
  })
    .then((res) => (res.ok ? res.json() : null))
    .catch(() => null);
  return ratesRequest;
}

/* Locales that render the local symbol the way shoppers expect (₦, GH₵, R). */
function localeFor(code) {
  switch (code) {
    case "NGN":
      return "en-NG";
    case "GHS":
      return "en-GH";
    case "ZAR":
      return "en-ZA";
    case "KES":
      return "en-KE";
    case "GBP":
      return "en-GB";
    case "EUR":
      return "de-DE";
    case "INR":
      return "en-IN";
    case "AED":
      return "en-AE";
    default:
      return "en-US";
  }
}

export function CountryProvider({ children }) {
  const [country, setCountryState] = useState(() => getStoredCountry());
  const [rates, setRates] = useState(FALLBACK_RATES);
  const [rateSource, setRateSource] = useState("bundled");
  const [ratesUpdatedAt, setRatesUpdatedAt] = useState(null);

  useEffect(() => {
    storeCountry(country.code);
  }, [country.code]);

  /* Live rates from the backend. One request per page load; the backend caches
     the upstream feed for an hour. */
  useEffect(() => {
    let alive = true;
    fetchRates().then((data) => {
      if (!alive || !data || !data.rates) return;
      const merged = { ...FALLBACK_RATES };
      Object.entries(data.rates).forEach(([code, value]) => {
        const num = Number(value);
        if (Number.isFinite(num) && num > 0) merged[code] = num;
      });
      setRates(merged);
      setRateSource(data.source || "live");
      setRatesUpdatedAt(data.updatedAt || null);
    });
    return () => {
      alive = false;
    };
  }, []);

  const setCountry = useCallback((code) => {
    const next = COUNTRIES.find((c) => c.code === code);
    if (next) setCountryState(next);
  }, []);

  const currency = country.currency;
  const rate = rates[currency] ?? 1;

  /** USD catalogue amount → amount in the visitor's currency. */
  const convert = useCallback(
    (usdAmount) => {
      const value = Number(usdAmount) || 0;
      return value * (rates[currency] ?? 1);
    },
    [currency, rates]
  );

  /**
   * Format a USD catalogue amount in the visitor's currency.
   * `formatPrice(98)` → "$98.00", "₦151,900", "GH₵1,489.60", "R1,793.40".
   * A second argument formats a raw amount already in `currency`.
   */
  const formatPrice = useCallback(
    (usdAmount) => {
      const value = convert(usdAmount);
      const digits = ZERO_DECIMAL.has(currency) ? 0 : 2;
      try {
        return new Intl.NumberFormat(localeFor(currency), {
          style: "currency",
          currency,
          currencyDisplay: "narrowSymbol",
          minimumFractionDigits: digits,
          maximumFractionDigits: digits,
        }).format(value);
      } catch {
        return `${country.symbol || ""}${value.toFixed(digits)}`;
      }
    },
    [convert, currency, country.symbol]
  );

  /** Format an amount that is already in the given currency (order receipts). */
  const formatIn = useCallback((amount, code) => {
    const digits = ZERO_DECIMAL.has(code) ? 0 : 2;
    try {
      return new Intl.NumberFormat(localeFor(code), {
        style: "currency",
        currency: code,
        currencyDisplay: "narrowSymbol",
        minimumFractionDigits: digits,
        maximumFractionDigits: digits,
      }).format(Number(amount) || 0);
    } catch {
      return `${code} ${Number(amount || 0).toFixed(digits)}`;
    }
  }, []);

  const value = useMemo(
    () => ({
      country,
      setCountry,
      currency,
      rate,
      rates,
      rateSource,
      ratesUpdatedAt,
      convert,
      formatPrice,
      formatIn,
      decimals: ZERO_DECIMAL.has(currency) ? 0 : 2,
    }),
    [country, setCountry, currency, rate, rates, rateSource, ratesUpdatedAt, convert, formatPrice, formatIn]
  );

  return <CountryContext.Provider value={value}>{children}</CountryContext.Provider>;
}

export function useCountry() {
  const ctx = useContext(CountryContext);
  if (!ctx) throw new Error("useCountry must be used within CountryProvider");
  return ctx;
}
