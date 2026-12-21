/**
 * Step 20 P2-E: two contract stacks run side by side. Stack 1 (today's registry and factory) keeps running for everyone on it;
 * stack 2 adds gold, bitcoin and foreign government bonds. The config names the stack new baskets are made on
 * (`new_basket_stack`); each engine stamps its drafts with its own stack, and a draft is only ever created on that stack's
 * factory, so a basket can never be bound to a registry that doesn't know its assets.
 */
export type Stack = 1 | 2;

interface StackConfig {
  services: { thesis_api: string; thesis_api2?: string };
  contracts: Record<string, string>;
  new_basket_stack?: number;
}

/** Stack 2 only when the config asks for it AND both its engine and its factory are configured. */
export function newBasketStack(cfg: StackConfig): Stack {
  return cfg.new_basket_stack === 2 && cfg.services.thesis_api2 && cfg.contracts.s2_vault_factory ? 2 : 1;
}

/** The engine (Stella, drafts, the asset list) for new baskets. */
export function engineUrl(cfg: StackConfig): string {
  return newBasketStack(cfg) === 2 ? cfg.services.thesis_api2! : cfg.services.thesis_api;
}

/** The factory to create `draft` on: its own stack's, and only if that is the stack new baskets use now. */
export function factoryForDraft(cfg: StackConfig, draft: { stack?: unknown }): string {
  const stack = draft?.stack === undefined ? 1 : Number(draft.stack);
  if (stack !== newBasketStack(cfg)) throw new Error("This draft was made for an earlier version of Constella's contracts. Draft it again.");
  return stack === 2 ? cfg.contracts.s2_vault_factory : cfg.contracts.vault_factory;
}

/** Every factory people's own baskets come from (for "My baskets"). */
export function ownFactories(cfg: StackConfig): string[] {
  return [cfg.contracts.vault_factory, cfg.contracts.s2_vault_factory].filter(Boolean);
}
