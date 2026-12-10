"use strict";
/* Every entry maps a destination country to the currency the store prices in
   for that country. Amounts are stored in USD and converted with live rates
   (see CountryContext), so this table only needs the ISO currency code. */
export const COUNTRIES = [
  { code: "NG", name: "Nigeria", currency: "NGN", symbol: "\u20A6", shipsTo: true },
  { code: "US", name: "United States", currency: "USD", symbol: "$", shipsTo: true },
  { code: "GB", name: "United Kingdom", currency: "GBP", symbol: "\xA3", shipsTo: true },
  { code: "CA", name: "Canada", currency: "CAD", symbol: "CA$", shipsTo: true },
  { code: "AU", name: "Australia", currency: "AUD", symbol: "A$", shipsTo: true },
  { code: "NZ", name: "New Zealand", currency: "NZD", symbol: "NZ$", shipsTo: true },
  { code: "GH", name: "Ghana", currency: "GHS", symbol: "GH\u20B5", shipsTo: true },
  { code: "ZA", name: "South Africa", currency: "ZAR", symbol: "R", shipsTo: true },
  { code: "KE", name: "Kenya", currency: "KES", symbol: "KSh", shipsTo: true },
  { code: "EG", name: "Egypt", currency: "EGP", symbol: "E\u00A3", shipsTo: true },
  /* Eurozone */
  { code: "DE", name: "Germany", currency: "EUR", symbol: "\u20AC", shipsTo: true },
  { code: "FR", name: "France", currency: "EUR", symbol: "\u20AC", shipsTo: true },
  { code: "IT", name: "Italy", currency: "EUR", symbol: "\u20AC", shipsTo: true },
  { code: "NL", name: "Netherlands", currency: "EUR", symbol: "\u20AC", shipsTo: true },
  { code: "ES", name: "Spain", currency: "EUR", symbol: "\u20AC", shipsTo: true },
  { code: "IE", name: "Ireland", currency: "EUR", symbol: "\u20AC", shipsTo: true },
  { code: "PT", name: "Portugal", currency: "EUR", symbol: "\u20AC", shipsTo: true },
  { code: "BE", name: "Belgium", currency: "EUR", symbol: "\u20AC", shipsTo: true },
  { code: "AT", name: "Austria", currency: "EUR", symbol: "\u20AC", shipsTo: true },
  { code: "FI", name: "Finland", currency: "EUR", symbol: "\u20AC", shipsTo: true },
  { code: "GR", name: "Greece", currency: "EUR", symbol: "\u20AC", shipsTo: true },
  { code: "LU", name: "Luxembourg", currency: "EUR", symbol: "\u20AC", shipsTo: true },
  /* Other markets */
  { code: "CH", name: "Switzerland", currency: "CHF", symbol: "CHF", shipsTo: true },
  { code: "NO", name: "Norway", currency: "NOK", symbol: "kr", shipsTo: true },
  { code: "DK", name: "Denmark", currency: "DKK", symbol: "kr", shipsTo: true },
  { code: "SE", name: "Sweden", currency: "SEK", symbol: "kr", shipsTo: true },
  { code: "JP", name: "Japan", currency: "JPY", symbol: "\xA5", shipsTo: true },
  { code: "KR", name: "South Korea", currency: "KRW", symbol: "\u20A9", shipsTo: true },
  { code: "IN", name: "India", currency: "INR", symbol: "\u20B9", shipsTo: true },
  { code: "SG", name: "Singapore", currency: "SGD", symbol: "S$", shipsTo: true },
  { code: "AE", name: "United Arab Emirates", currency: "AED", symbol: "\u062F.\u0625", shipsTo: true },
  { code: "SA", name: "Saudi Arabia", currency: "SAR", symbol: "SAR", shipsTo: true },
  { code: "BR", name: "Brazil", currency: "BRL", symbol: "R$", shipsTo: true },
  { code: "MX", name: "Mexico", currency: "MXN", symbol: "MX$", shipsTo: true },
];

/** Nigeria first: it is the home market and the default destination. */
export const DEFAULT_COUNTRY =
  COUNTRIES.find((c) => c.code === "NG") ?? COUNTRIES[0];
