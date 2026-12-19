/** A new account used to land on an empty basket with no way to get test money except on the basket page (19 Dec 2026). */
import { offerTestMoney } from "../src/core/home";
import { friendlyChainError } from "../src/core/errors";

describe("test money on Home", () => {
  it("is offered to a passkey account with no dollars, on testnet only", () => {
    expect(offerTestMoney({ kind: "passkey", usdc: 0n, network: "testnet" })).toBe(true);
    expect(offerTestMoney({ kind: "passkey", usdc: 5n, network: "testnet" })).toBe(false);
    expect(offerTestMoney({ kind: "passkey", usdc: undefined, network: "testnet" })).toBe(false); // still loading: no flicker
    expect(offerTestMoney({ kind: "passkey", usdc: 0n, network: "mainnet" })).toBe(false);
  });
  it("is not offered to a wallet, which must accept USDC first (the basket page walks through that)", () => {
    expect(offerTestMoney({ kind: "wallet", usdc: 0n, network: "testnet" })).toBe(false);
    expect(offerTestMoney({ kind: undefined, usdc: 0n, network: "testnet" })).toBe(false);
  });
  it("explains the once-a-day limit in plain words", () => {
    expect(friendlyChainError("RATE_LIMITED: once a day")).toMatch(/one top-up a day/);
    expect(friendlyChainError("RATE_LIMITED: too many actions from this client today")).toMatch(/a lot of activity/); // not a faucet problem
  });
});
