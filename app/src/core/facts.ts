/**
 * Step 12: facts anyone can check ("verify, don't trust"). Every deployed
 * contract has a plain-language role; every rule says where it is enforced.
 * Wording follows the copy rules: never "audited", "guaranteed" or "safe".
 * Admin powers are stated exactly as the vault contract allows them.
 */
export interface Role { name: string; role: string }

export const CONTRACT_ROLES: Record<string, Role> = {
  vault: { name: "Cash Reserve basket (shared)", role: "The shared basket anyone can join: holds its assets, issues shares, enforces its signed rules on every trade." },
  vault_blend: { name: "Cash Reserve basket (same contract as above)", role: "The same shared basket, recorded under its Blend-sleeve name in our deployment notes." },
  vault_eurc: { name: "Euro test basket (retired)", role: "An earlier euro-cash test basket from before baskets were thesis-driven; kept for its history." },
  vault_factory: { name: "Basket factory", role: "Creates each user's own private basket in one signature and binds the user's signed rules to it." },
  vault_factory_v1: { name: "Basket factory, version 1 (superseded)", role: "Earlier factory; baskets it created still work and are still sponsored and rebalanced." },
  vault_factory_v2: { name: "Basket factory, version 2 (superseded)", role: "Earlier factory; baskets it created still work and are still sponsored and rebalanced." },
  vault_factory_v3: { name: "Basket factory, version 3 (superseded)", role: "Earlier factory; its five baskets still work and are rebalanced, and each is sponsored by name (since 21 Dec the fee sponsor trusts stack 2's factory in its place)." },
  policy: { name: "Rules (policy) contract", role: "Stores each basket's signed rules and their fingerprint (policy hash); checks every rebalance against them." },
  registry: { name: "Asset registry", role: "The closed list of assets a basket may hold, with issuer, type and how fast each can be cashed out." },
  oracle: { name: "Price oracle", role: "Publishes prices on chain from independent sources; freezes a price when sources go stale or disagree." },
  collateral_oracle: { name: "Collateral Passport price feed", role: "Serves one conservative price per basket token to lenders in the standard SEP-40 format; no price, no lending." },
  s2_vault_world: { name: "World Reserve basket (shared, stack 2)", role: "Dollars, US, Mexican and Brazilian government bonds, test gold and test bitcoin, in one basket anyone can join." },
  s2_registry: { name: "Asset registry (stack 2)", role: "The approved assets with gold, bitcoin and foreign government bonds, and who can freeze each one." },
  s2_policy: { name: "Rules contract (stack 2)", role: "Checks every trade of a stack-2 basket against its signed limits." },
  s2_vault_factory: { name: "Basket factory (stack 2)", role: "Creates stack-2 baskets with the newest basket code; the fee sponsor trusts it, so its baskets' fees are paid for passkey users." },
  vault_treasury: { name: "Treasury Reserve basket (shared)", role: "The second shared basket anyone can join: dollars, a little lending, and US Treasuries." },
  blend_pool: { name: "Constella's Blend lending pool", role: "The lending market baskets supply USDC to." },
  borrow_pool: { name: "Borrowing market", role: "Where a shared basket can be locked to borrow USDC. It runs Blend's published code; baskets can be locked here but never borrowed by anyone else." },
  account_factory: { name: "Passkey account factory", role: "Creates passkey accounts; its account code can only change after a 48-hour public delay." },
  verifier: { name: "Passkey signature verifier", role: "Checks the Face ID / fingerprint (WebAuthn) signatures that passkey accounts are signed with." },
  device_registry: { name: "Device registry", role: "Lets an account's first device add other devices, each signing under its own limited rule." },
  recovery_registry: { name: "Recovery registry", role: "Installs an account's guardians and finishes a recovery after its 48-hour wait; guardians can never move money." },
  threshold_policy: { name: "Guardian threshold policy", role: "Requires the chosen number of guardians (M of N) to approve a recovery." },
  fee_sponsor: { name: "Fee sponsor", role: "Pays network fees for passkey users, only for allowed contracts and functions, with per-user limits." },
  fee_sponsor_v1: { name: "Fee sponsor, version 1 (retired)", role: "Earlier fee sponsor, no longer used by the relayer; kept for its history." },
  fee_sponsor_v2: { name: "Fee sponsor, version 2 (retired)", role: "Earlier fee sponsor, no longer used by the relayer; kept for its history." },
};

export const EXTERNAL: { name: string; address: string; role: string }[] = [
  { name: "Circle CCTP forwarder (testnet)", address: "CA66Q2WFBND6V4UEB7RD4SAXSVIWMD6RA4X3U32ELVFGXV5PJK4T4VSZ",
    role: "Circle's contract that mints USDC arriving from other chains and forwards it to your account." },
];

export interface Rule { topic: string; value: string; where: string; label: "rule" | "example" }

export const RULES: Rule[] = [
  { topic: "Fee", value: "10% of profit above the high-water mark, never more than 0.20% of assets a year; nothing when there is no profit. No deposit or withdrawal fee.", where: "basket contract", label: "rule" },
  { topic: "Fee example", value: "$100,000 earning 2.4% a year: 10% of $2,400 is $240, capped at 0.20% of $100,000 = $200.", where: "illustration", label: "example" },
  { topic: "Code upgrades", value: "Proposed in public and executable only after 48 hours, so anyone can leave first.", where: "basket and factory contracts", label: "rule" },
  { topic: "Trading routes", value: "A new trading route for a basket takes effect only after 48 hours.", where: "basket contract", label: "rule" },
  { topic: "Price sources", value: "A change of price sources waits 48 hours; prices freeze when sources go stale or disagree.", where: "price oracle", label: "rule" },
  { topic: "Account recovery", value: "A new passkey approved by guardians takes over only after 48 hours; the owner can cancel meanwhile.", where: "passkey account", label: "rule" },
  { topic: "Every trade", value: "Checked against the basket's signed rules: bands, single-asset and issuer caps, instant-cash floor, maximum slippage. If any fails, the whole trade is undone.", where: "rules contract + basket contract", label: "rule" },
  { topic: "Limits", value: "Basket and per-person deposit caps can only be lowered in place, never raised.", where: "basket contract", label: "rule" },
];

export const ADMIN_POWERS = {
  can: [
    "Pause a basket: deposits, redemptions and transfers stop. A pause ends by itself within 7 days (decision D-T, live on testnet since 3 Dec 2026); after it ends, exits stay open for at least 7 days before another pause is allowed.",
    "Lower its deposit caps.",
    "Choose the keeper that proposes rebalances (every rebalance is still checked against the signed rules).",
    "Propose a new trading route or a code upgrade, effective only after 48 hours in public.",
    "Choose who else can pause the basket.",
    "Update the basket's list of assets, but only to match its signed rules, and never to drop an asset it still holds.",
  ],
  cannot: [
    "Withdraw or move anyone's money: there is no such function in the basket contract.",
    "Change your own basket's signed rules: only you can, and loosening them waits 48 hours.",
    "Skip the 48-hour wait on upgrades and trading routes.",
  ],
  who: "For your own basket, the admin is you. For the shared baskets (the Cash Reserve, the Treasury Reserve and the World Reserve), the admin is Constella. It also owns their signed rules: it can tighten them at once, and loosen them only after 48 hours in public.",
};

export const FAQ: { q: string; a: string }[] = [
  { q: "Can I lose money?", a: "Yes. An issuer can fail or freeze, a stablecoin can lose its peg, a lending market can take a loss, and smart contracts can have bugs. The rules limit how much sits with any one issuer or asset and keep a slice in instant cash; they don't remove risk." },
  { q: "What are the US Treasuries in my basket?", a: "USTRY is a token issued by Etherfuse, backed by US Treasury notes held at regulated custodians; its value grows slowly as interest builds up. Its price comes from two feeds, Etherfuse's published value and RedStone's, and both follow the issuer's own price. The price is never from exchange trades (thin exchange markets are how a Stellar lending pool lost about $10.8M in Feb 2026). If the two disagree or go stale, the price is treated as unavailable and nothing trades. On testnet, Constella relays both prices because contracts can't read mainnet and RedStone has no testnet USTRY feed; on mainnet, RedStone is read directly on chain. Etherfuse can freeze or claw back USTRY tokens, and USTRY is not offered to US persons. Testnet USTRY tokens are test tokens priced at the real bond's value." },
  { q: "Is Constella audited?", a: "Not yet. An outside audit comes before any public launch. Everything today runs on Stellar testnet with test money." },
  { q: "Who holds my money?", a: "The basket's smart contract. Only you can redeem your shares. Constella cannot withdraw your funds (see the admin powers above)." },
  { q: "What does the AI decide?", a: "Nothing that moves money. It reads your thesis and drafts a basket; you review and sign; from then on the contracts check every trade against your signed rules, not against the AI." },
  { q: "What if a price freezes?", a: "You can still redeem: you get the cash part immediately and a claim for the frozen part, which the keeper pays in USDC once the price returns." },
  { q: "What happens if I borrow against my basket?", a: "The part you lock stays yours and keeps earning, but you can't cash it out until you pay back. There is no due date; interest adds up until you do. If the locked part loses too much value, some or all of it can be sold to pay back the loan, without notice. The app lets you borrow at most 70% of what the lending market would allow, so there is room before that point, but it can still happen." },
  { q: "What if Constella disappears?", a: "Your shares and the contracts stay on chain. Redeeming needs only a Stellar transaction; our relayer just pays the fee for you today." },
  { q: "Can Constella block my exit?", a: "For your own basket, no: you are its admin. Constella can pause a shared basket, which stops redemptions too (and, if it is locked for a loan, unlocking it), but for at most 7 days: a pause ends by itself within 7 days, and then exits stay open for at least 7 days before another pause is allowed. This is enforced by the basket contract, not by a promise." },
  { q: "Are the yields guaranteed?", a: "No. Testnet lending yield is 0% because nobody borrows there. Any number labelled 'example' is an illustration, not a promise." },
];

const explorer = (a: string) => `https://stellar.expert/explorer/testnet/contract/${a}`;

/** Machine-readable copy: addresses, roles, rules. Live numbers are never baked in. */
export function factsJson(cfg: { contracts: Record<string, string> }) {
  return {
    name: "Constella", network: "testnet", updated_from: "app/config.testnet.json",
    contracts: Object.entries(cfg.contracts).map(([key, address]) => ({ key, address, ...(CONTRACT_ROLES[key] ?? { name: key, role: "" }), explorer: explorer(address) })),
    external: EXTERNAL.map((e) => ({ ...e, explorer: explorer(e.address) })),
    rules: RULES, admin_powers: ADMIN_POWERS, faq: FAQ,
    live_numbers: "Not stored here on purpose: read them from the chain (Soroban RPC) or the app's facts page, where each is labelled live.",
    status: "Stellar testnet, test money, not yet audited.",
  };
}

export const explorerLink = explorer;

export interface BackingRow { asset_id: string; contract_address: string; booked: bigint; held: bigint | null; status: "backed" | "short" | "lending" }

/** What the basket's books say it holds vs what each token contract says it
 * actually holds. Lending (Blend) positions are bTokens inside the pool: shown
 * as booked, and the basket re-measures them after every trade. */
export function backingRows(sleeves: { asset_id: string; contract_address: string; current_balance: bigint }[],
                            held: Record<string, bigint>, lending: Set<string>): BackingRow[] {
  return sleeves.map((s) => {
    const booked = BigInt(s.current_balance);
    if (lending.has(s.contract_address)) return { asset_id: s.asset_id, contract_address: s.contract_address, booked, held: null, status: "lending" };
    const h = held[s.contract_address] ?? 0n;
    return { asset_id: s.asset_id, contract_address: s.contract_address, booked, held: h, status: h >= booked ? "backed" : "short" };
  });
}
