/**
 * Step 13: Collateral Passport per basket - everything a lender needs, read from
 * the basket's own views (get_redemption_capacity, get_risk_sheet,
 * get_listing_kit) and the SEP-40 collateral feed. Nothing is estimated here.
 */
import { xdr } from "@stellar/stellar-sdk";
import { Chain, sv } from "./chain";

export interface Capacity { instant: bigint; in_24h: bigint; in_1w: bigint; longer: bigint }

export function capacityRows(c: Capacity) {
  const steps: [string, bigint][] = [["Right now", c.instant], ["Within 24 hours", c.in_24h], ["Within a week", c.in_1w], ["Longer", c.longer]];
  const total = steps.reduce((n, [, v]) => n + v, 0n);
  let run = 0n;
  return steps.map(([label, v]) => {
    run += v;
    return { label, cumulative: run, pct: total > 0n ? Number((run * 100n) / total) : 0 };
  });
}

export function ltvText(r: { recommended_ltv_bps: number; recommended_haircut_bps: number }): string {
  if (r.recommended_ltv_bps <= 0) return "No borrowing power recommended";
  return `Borrow up to ${r.recommended_ltv_bps / 100}% of its value (${r.recommended_haircut_bps / 100}% haircut)`;
}

export async function readPassport(chain: Chain, vault: string) {
  const co = chain.cfg.contracts.collateral_oracle;
  const asset = xdr.ScVal.scvVec([sv.sym("Stellar"), sv.addr(vault)]);
  const [cap, risk, kit, listed, price] = await Promise.all([
    chain.view(vault, "get_redemption_capacity"), chain.view(vault, "get_risk_sheet"), chain.view(vault, "get_listing_kit"),
    chain.view(co, "is_listed", [sv.addr(vault)]).catch(() => false), chain.view(co, "lastprice", [asset]).catch(() => null),
  ]);
  return {
    capacity: { instant: BigInt(cap.instant), in_24h: BigInt(cap.in_24h), in_1w: BigInt(cap.in_1w), longer: BigInt(cap.longer) } as Capacity,
    risk: { recommended_ltv_bps: Number(risk.recommended_ltv_bps), recommended_haircut_bps: Number(risk.recommended_haircut_bps),
            weighted_avg_redemption_hours: Number(risk.weighted_avg_redemption_hours) },
    kit: { share_token: String(kit.share_token), numeraire: String(kit.numeraire), liquidation_threshold_bps: Number(kit.liquidation_threshold_bps) },
    listed: Boolean(listed), price: price ? BigInt(price.price) : null, feed: co,
  };
}
