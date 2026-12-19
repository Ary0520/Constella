/** Home shows test money to a passkey account that has none. A wallet must first accept USDC, which the basket page guides. */
export function offerTestMoney(x: { kind?: "passkey" | "wallet"; usdc: bigint | undefined; network: string }): boolean {
  return x.network === "testnet" && x.kind === "passkey" && x.usdc === 0n;
}
