/** Vault contract errors (VaultError codes) and service errors, in plain words. */
const VAULT_ERRORS: Record<string, string> = {
  "4": "This basket is paused by its admin, so it cannot take this action right now.",
  "8": "The basket does not have enough cash to pay this out right now. Redeem less, or wait for the keeper to raise cash.",
  "9": "That is more than this basket can pay in dollars right now. Take out less, or use \"Take everything as it is\".",
  "32": "This basket has traded enough for today. It goes on tomorrow.",
  "33": "This part still can't be sent: the lending pool is out of cash, or the account can't hold the token. Try again later.",
  "34": "Money that went into a shared basket less than a day ago can leave in dollars now, or as it is from tomorrow.",
  "10": "A price is unavailable right now, so a normal redemption cannot value your shares. Use \"Redeem while a price is unavailable\" below.",
  "18": "This basket is full (its total limit).",
  "19": "That is above this basket's per-person limit.",
};
export function friendlyChainError(m: string): string {
  const code = /Error\(Contract, #(\d+)\)/.exec(m)?.[1];
  if (code && VAULT_ERRORS[code]) return VAULT_ERRORS[code];
  if (/RATE_LIMITED.*actions|capacity for actions/i.test(m)) return "That's a lot of activity from this connection today. Try again tomorrow, or connect a Stellar wallet, which pays its own small fees.";
  if (/RATE_LIMITED|once a day/i.test(m)) return "The test-USDC faucet gives each account one top-up a day. Try again tomorrow.";
  if (/FAUCET_EMPTY/.test(m)) return "The test-money faucet is empty right now. Please try again later.";
  if (/FEE_TOO_HIGH/.test(m)) return "The network asked a higher fee for this step than Constella pays right now, so nothing was sent and no money moved. Try again in a few minutes, or connect a Stellar wallet, which pays its own small fee.";
  if (/faucet_refused|trustline/i.test(m)) return "This wallet needs to accept USDC first (button above).";
  if (/NotAllowedError|timed out/i.test(m)) return "The signature prompt was closed. Nothing was sent.";
  return m;
}
