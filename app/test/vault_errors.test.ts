import { friendlyChainError } from "../src/screens/Vault";
it("vault errors read as plain words; unknown ones pass through", () => {
  expect(friendlyChainError("SIMULATION_FAILED: HostError: Error(Contract, #10)")).toMatch(/price is unavailable/);
  expect(friendlyChainError("SIMULATION_FAILED: HostError: Error(Contract, #19)")).toMatch(/per-person limit/);
  expect(friendlyChainError("RATE_LIMITED: once a day")).toMatch(/one top-up a day/);
  expect(friendlyChainError("something else")).toBe("something else");
});

// 21 Dec 2026: a $5 deposit showed "FEE_TOO_HIGH: 3239096 > 3000000". The cause (rent on shared storage) is fixed in the
// keeper; if the network ever asks more than we pay for again, people read plain words, not the relayer's code.
import { friendlyChainError as f20 } from "../src/core/errors";
describe("network fee above what Constella pays", () => {
  it("is explained in plain words, with what to do", () => {
    const m = f20("FEE_TOO_HIGH: 3239096 > 3000000");
    expect(m).not.toMatch(/FEE_TOO_HIGH|3239096/);
    expect(m).toMatch(/fee/i);
    expect(m).toMatch(/try again|wallet/i);
    expect(m).toMatch(/nothing was sent|not moved|no money/i);
  });
});
