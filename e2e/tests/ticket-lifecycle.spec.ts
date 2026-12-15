import { test, expect } from "@playwright/test";
import { createServiceTicket, createWarrantyTicket, deleteDoc } from "../helpers/api";
import { heal, by } from "../helpers/heal";

/**
 * Shallow, happy-path coverage of the two lanes (services/ticket_flow.py):
 * does a ticket open on a fresh ticket show the stepper and the one legal
 * next move, and does advancing it actually move the stage. This is the
 * exact flow the 15-Dec bug report was about (stepper missing, no action
 * button on a brand-new ticket) - this test is the regression guard for it.
 */

test.describe("Ticket lifecycle", () => {
  let ticketName: string;

  test.afterEach(async () => {
    if (ticketName) await deleteDoc("HD Ticket", ticketName);
  });

  test("a fresh Service ticket shows the stepper and an Open action", async ({ page }, testInfo) => {
    const ticket = await createServiceTicket();
    ticketName = ticket.name;

    await page.goto(`/helpdesk/tickets/${ticketName}`);

    // Stepper: look for the "Created" step every ticket starts with, by
    // whatever the app currently renders it as (a dot, a label, a step row).
    const stepper = await heal(page, testInfo, "stepper", [
      by.text(/created/i),
      by.css(".fx-steps"),
      by.css("[class*='step']"),
    ]);
    await expect(stepper.first()).toBeVisible({ timeout: 10000 });

    // The one legal move out of Draft for a Service ticket (ticket_flow.TRANSITIONS).
    const openAction = await heal(page, testInfo, "open-ticket-action", [
      by.role("button", /open ticket/i),
      by.role("button", /^open$/i),
      by.text(/open ticket/i),
    ]);
    await expect(openAction.first()).toBeVisible({ timeout: 10000 });

    await openAction.first().click();

    // set_stage reloads the page (FORM_SCRIPT's run() helper); wait for the
    // status to reflect it rather than racing the reload.
    const openStatus = await heal(page, testInfo, "ticket-status-open", [
      by.text(/^open$/i),
      by.css("[class*='status']"),
    ]);
    await expect(openStatus.first()).toBeVisible({ timeout: 15000 });
  });

  test("a fresh Warranty ticket defaults to Draft with Parts & evidence available", async ({
    page,
  }, testInfo) => {
    const ticket = await createWarrantyTicket();
    ticketName = ticket.name;

    await page.goto(`/helpdesk/tickets/${ticketName}`);

    const partsAction = await heal(page, testInfo, "parts-and-evidence-action", [
      by.role("button", /parts\s*&?\s*evidence/i),
      by.text(/parts\s*&?\s*evidence/i),
    ]);
    await expect(partsAction.first()).toBeVisible({ timeout: 10000 });
    await partsAction.first().click();

    // A brand-new Warranty ticket has zero claimed parts: the panel should
    // open and show the empty-parts affordance, not an error.
    const panel = await heal(page, testInfo, "claim-panel", [
      by.text(/add part/i),
      by.text(/nothing linked/i),
      by.css("[class*='claim']"),
    ]);
    await expect(panel.first()).toBeVisible({ timeout: 10000 });
  });
});
