/** People-facing names for registry asset ids and sleeve types. */
const NAMES: Record<string, string> = {
  USDC: "US dollar cash (USDC)",
  EURC: "Euro cash (EURC)",
  BLEND_USDC_SUPPLY: "USDC lending on Blend",
  USTRY: "US Treasuries (USTRY)",
  BENJI: "Franklin OnChain US Gov. Money Fund (BENJI)",
  USDY: "Ondo US Dollar Yield (USDY)",
  SPIKO_USTBL: "Spiko US T-Bills",
  SPIKO_EUTBL: "Spiko Euro T-Bills",
  // Step 20 (testnet): test stand-ins are named as tests everywhere
  TGOLD: "Test gold (stand-in for tokenized gold)",
  TBTC: "Test bitcoin (stand-in for tokenized bitcoin)",
  CETES: "Mexican government bonds (CETES)",
  TESOURO: "Brazilian government bonds (TESOURO)",
};
export const assetName = (id: string) => NAMES[id] ?? id.replace(/_/g, " ");
export const COLORS = ["#14121C", "#6A5CE0", "#B9B0F2", "#2F9E6E", "#B7791F", "#A19EB0"];

/** Plain words for a registry sleeve type (the Assets page never shows internal codes). */
const SLEEVES: Record<string, string> = {
  cash: "Cash", lending: "Lending", usd_gov_fund: "US government fund", eur_sovereign: "Euro government bonds",
  yield_dollar: "Yield dollar", equity: "Equities", xlm: "XLM",
  gold: "Gold", bitcoin: "Bitcoin", foreign_sovereign: "Foreign government bonds", corporate_credit: "Corporate credit",
};
export const sleeveLabel = (type: string, currency: string) =>
  `${SLEEVES[type] ?? (type.charAt(0).toUpperCase() + type.slice(1)).replace(/_/g, " ")} · ${currency}`;

/** An asset id that wraps only after its underscores on narrow screens. */
export const breakableId = (id: string) => id.replace(/_/g, "_​");
