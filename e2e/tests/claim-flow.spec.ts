import { test, expect } from "@playwright/test";
import { createWarrantyTicket, deleteDoc } from "../helpers/api";
import { heal, by } from "../helpers/heal";

/**
 * Shallow coverage of the Parts & evidence panel (public/js/fleeto_helpdesk.js,
 * window.fxClaimPanel): can an agent open a Warranty ticket's claim panel and
 * add a part to it. Settlement, inspection and credit-note chains are covered
 * by the Python integration suite (test_helpdesk_ticket.py); this is the one
 * slice of that flow that only exists in the browser.
 *
 * Uses the demo vehicle's chassis (demo.py / demo_users.py seed data) so the
 * part's serial is actually registered to it - the Add Part form only takes
 * a serial + issue text, and fills component_type itself via a Konnect
 * lookup keyed off serial+chassis, so a serial the vehicle doesn't carry
 * would need an override_reason instead of just adding cleanly.
 */

const DEMO_CHASSIS = "MD9DEMXX260000001";
const DEMO_MOTOR_SERIAL = "DEMO-MTR-01";

test.describe("Claim panel", () => {
  let ticketName: string;

  test.afterEach(async () => {
    if (ticketName) await deleteDoc("HD Ticket", ticketName);
  });

  test("an agent can add a part to a Warranty claim", async ({ page }, testInfo) => {
    const ticket = await createWarrantyTicket({ fx_chassis_no: DEMO_CHASSIS });
    ticketName = ticket.name;

    await page.goto(`/helpdesk/tickets/${ticketName}`);

    const partsAction = await heal(page, testInfo, "parts-and-evidence-action", [
      by.role("button", /parts\s*&?\s*evidence/i),
      by.text(/parts\s*&?\s*evidence/i),
    ]);
    await partsAction.first().click();

    const serialField = await heal(page, testInfo, "serial-no-field", [
      by.label(/serial number of the faulty part/i),
      by.role("textbox", /serial/i),
      by.css("input[placeholder*='serial' i]"),
    ]);
    await serialField.first().fill(DEMO_MOTOR_SERIAL);

    const issueField = await heal(page, testInfo, "issue-field", [
      by.label(/what is wrong with it/i),
      by.role("textbox", /wrong/i),
    ]);
    await issueField.first().fill("E2E: motor makes a grinding noise.");

    const addPart = await heal(page, testInfo, "add-part-button", [
      by.role("button", /^add part$/i),
    ]);
    await addPart.first().click();

    const addedRow = await heal(page, testInfo, "claimed-part-row", [
      by.text(new RegExp(DEMO_MOTOR_SERIAL, "i")),
    ]);
    await expect(addedRow.first()).toBeVisible({ timeout: 10000 });

    // The row should also show the component type Konnect resolved it to -
    // confirms the lookup ran, not just that a row got inserted.
    const motorComponent = await heal(page, testInfo, "claimed-part-component", [
      by.text(/^motor$/i),
    ]);
    await expect(motorComponent.first()).toBeVisible({ timeout: 10000 });
  });
});
