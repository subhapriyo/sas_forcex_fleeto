import { Locator, Page, TestInfo, expect } from "@playwright/test";

/**
 * A "self-healing" locator: try a list of ways to find the same element, in
 * order of how specific/stable they are, and use whichever one actually
 * finds something. If the first (most specific) strategy breaks - a label
 * gets reworded, a data-testid gets renamed - the test still passes on a
 * looser fallback instead of failing outright, and the report says which
 * strategy was used so a drifting locator shows up before it breaks for good.
 *
 * This is deliberately simple: an ordered list of locator factories, first
 * match wins. No AI, no DOM diffing - just graceful fallback + visibility
 * into which fallback fired.
 */

export type Strategy = { label: string; locate: (page: Page) => Locator };

export async function heal(
  page: Page,
  testInfo: TestInfo,
  name: string,
  strategies: Strategy[],
  opts: { timeout?: number } = {}
): Promise<Locator> {
  const timeout = opts.timeout ?? 5000;
  const tried: string[] = [];
  for (let i = 0; i < strategies.length; i++) {
    const { label, locate } = strategies[i];
    const locator = locate(page);
    try {
      await locator.first().waitFor({ state: "attached", timeout: i === 0 ? timeout : 1500 });
      if (i > 0) {
        // Not the primary strategy: flag it so a human notices the primary one is drifting.
        await testInfo.attach(`heal:${name}`, {
          body: `Primary locator missed; used fallback #${i} (${label}). Tried first: ${tried.join(" | ")}`,
          contentType: "text/plain",
        });
      }
      return locator;
    } catch {
      tried.push(label);
    }
  }
  throw new Error(
    `heal("${name}"): none of ${strategies.length} locator strategies found anything. Tried: ${tried.join(" | ")}`
  );
}

/** Common strategy builders, so test files read as intent, not CSS. */
export const by = {
  role: (role: Parameters<Page["getByRole"]>[0], name: string | RegExp): Strategy => ({
    label: `role=${String(role)} name=${name}`,
    locate: (page) => page.getByRole(role, { name }),
  }),
  text: (text: string | RegExp): Strategy => ({
    label: `text=${text}`,
    locate: (page) => page.getByText(text),
  }),
  label: (text: string | RegExp): Strategy => ({
    label: `label=${text}`,
    locate: (page) => page.getByLabel(text),
  }),
  testId: (id: string): Strategy => ({
    label: `testid=${id}`,
    locate: (page) => page.getByTestId(id),
  }),
  css: (selector: string): Strategy => ({
    label: `css=${selector}`,
    locate: (page) => page.locator(selector),
  }),
};

/** Assert something is visible using a healed locator, in one call. */
export async function expectHealedVisible(
  page: Page,
  testInfo: TestInfo,
  name: string,
  strategies: Strategy[]
) {
  const locator = await heal(page, testInfo, name, strategies);
  await expect(locator.first()).toBeVisible();
}
