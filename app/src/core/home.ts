/** Home shows test money to a passkey account that has none. A wallet must first accept USDC, which the basket page guides. */
import type { Position } from "./vaults";
export function offerTestMoney(x: { kind?: "passkey" | "wallet"; usdc: bigint | undefined; network: string }): boolean {
  return x.network === "testnet" && x.kind === "passkey" && x.usdc === 0n;
}

/** What someone's baskets are worth, counting only those with a price; `unpriced` says how many held ones were left out. */
export function homeTotals(rows: { pos: Position }[]): { total: bigint; held: number; unpriced: number } {
  const held = rows.filter((r) => r.pos.value === null || r.pos.value > 0n);
  return { total: held.reduce((n, r) => n + (r.pos.value ?? 0n), 0n), held: held.length, unpriced: held.filter((r) => r.pos.value === null).length };
}

/** Read each item on its own, so one that fails never hides the others. If all of them fail, it is the network: pass that on. */
export async function readEach<A, B>(items: A[], read: (item: A) => Promise<B>): Promise<{ rows: B[]; failed: A[] }> {
  const got = await Promise.allSettled(items.map(read));
  const rows = got.flatMap((g) => (g.status === "fulfilled" ? [g.value] : []));
  const bad = got.find((g): g is PromiseRejectedResult => g.status === "rejected");
  if (bad && rows.length === 0) throw bad.reason;
  return { rows, failed: items.filter((_, i) => got[i].status === "rejected") };
}
