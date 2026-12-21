/** Step 20 (21 Dec 2026): what an asset's issuer can do to holders, from the registry's on-chain record (set_issuer_powers). */
export interface Powers { can_freeze: boolean; can_claw_back: boolean; can_pause: boolean; can_upgrade: boolean; source: string; checked_at: bigint | number }

/** One plain sentence. `null` = nobody has recorded it yet, which is never the same as "no powers". */
export function powersText(p: Powers | null): string {
  if (!p) return "Who can freeze it hasn't been recorded yet.";
  const can: string[] = [];
  if (p.can_freeze && p.can_claw_back) can.push("freeze it and take it back");
  else if (p.can_freeze) can.push("freeze it");
  else if (p.can_claw_back) can.push("take it back");
  if (p.can_pause) can.push("pause all transfers");
  if (p.can_upgrade) can.push("change the token's code");
  if (!can.length) return "Its issuer can't freeze it, take it back, pause it or change it.";
  return `Its issuer can ${can.length === 1 ? can[0] : can.slice(0, -1).join(", ") + " and " + can[can.length - 1]}.`;
}
