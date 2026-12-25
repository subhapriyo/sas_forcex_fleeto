import { test, expect } from "@playwright/test";
import { createServiceTicket, advanceServiceTicketToBookable, deleteDoc, updateDoc, getList } from "../helpers/api";
import { heal, by } from "../helpers/heal";

/**
 * Shallow coverage of the Technician Board (page/fx_technician_board):
 * a Service ticket at Tech Co Replied is bookable, and booking it from the
 * board's "+ Book" button actually creates the booking and shows it. Job
 * card / job expense submission (what follows a booking) is covered by the
 * Python integration suite; this is the one UI step that isn't.
 */

test.describe("Technician board booking", () => {
  let ticketName: string;

  test.afterEach(async () => {
    if (!ticketName) return;
    // Bookings link back to the ticket; clear them first so the ticket
    // delete below doesn't trip a link-exists check. The demo agent has no
    // Delete permission on FX Technician Booking by design (only create/
    // write, same as a real Care Desk user) - cancel instead when that
    // happens, which frees the slot even though the row stays around.
    const bookings = await getList("FX Technician Booking", { ticket: ticketName });
    for (const b of bookings) {
      const name = String(b.name);
      if (!(await deleteDoc("FX Technician Booking", name))) {
        await updateDoc("FX Technician Booking", name, { status: "Cancelled" });
      }
    }
    await deleteDoc("HD Ticket", ticketName);
  });

  test("a bookable Service ticket can be scheduled from the board", async ({ page }, testInfo) => {
    const ticket = await createServiceTicket();
    ticketName = ticket.name;
    await advanceServiceTicketToBookable(ticketName);

    await page.goto("/desk/fx-technician-board");

    // The ticket should show up in "Waiting for a technician" before it's booked.
    const waitingTicket = await heal(page, testInfo, "waiting-ticket-chip", [
      by.css(`a.fxb-ticket:has-text("${ticketName}")`),
      by.text(new RegExp(ticketName)),
    ]);
    await expect(waitingTicket.first()).toBeVisible({ timeout: 15000 });

    // The board hides "+ Book" for any slot whose start time has already
    // passed today (by design - you can't book an already-started slot).
    // Running this suite late in the day would otherwise hide every slot.
    // Move to tomorrow first, so every slot is always still bookable
    // regardless of what time the suite runs.
    const nextDayButton = await heal(page, testInfo, "next-day-button", [
      by.role("button", /^next\b/i),
      by.css("button:has-text(\"Next\")"),
    ]);
    const boardReloaded = page.waitForResponse((resp) =>
      resp.url().includes("sas_forcex_fleeto.forcex_fleeto.api.technician_board.get_board") && resp.ok()
    );
    await nextDayButton.first().click();
    await boardReloaded;

    const bookButton = await heal(page, testInfo, "book-slot-button", [
      by.css("button.fxb-add"),
      by.role("button", /\+?\s*book/i),
    ]);
    await bookButton.first().click();

    const ticketField = await heal(page, testInfo, "booking-ticket-field", [
      by.css('.modal [data-fieldname="ticket"] input'),
      by.label(/service ticket/i),
    ]);
    // Frappe's Link field awesomplete dropdown only populates on real
    // keystrokes - a plain .fill() sets the value without firing them, so
    // the suggestion list never opens.
    await ticketField.first().click();
    await ticketField.first().pressSequentially(ticketName, { delay: 60 });
    // Frappe's current Link control renders an ARIA combobox/listbox, not the
    // old awesomplete <ul><li> markup - pick the matching option by role.
    const suggestion = await heal(page, testInfo, "booking-ticket-suggestion", [
      by.role("option", new RegExp(ticketName)),
      by.css(`[role="option"]:has-text("${ticketName}")`),
    ]);
    await suggestion.first().click();

    // Leave the WhatsApp notify checkbox as the form's own default; this is a
    // local dev site with no WhatsApp credentials, so don't assume one way
    // or the other beyond what the dialog already has set.

    const bookPrimary = await heal(page, testInfo, "booking-confirm-button", [
      by.role("button", /^book$/i),
      by.css(".modal .btn-primary"),
    ]);
    await bookPrimary.first().click();

    // The dialog closing is the UI's own signal that book_slot succeeded
    // (it only calls d.hide() inside the success callback; a server-side
    // validation error leaves the dialog open with a message instead).
    await expect(page.getByRole("dialog")).toBeHidden({ timeout: 15000 });

    // Confirm server-side rather than chasing the board's transient "Booked"
    // toast or waiting on its own refresh: the booking really exists.
    await expect
      .poll(async () => (await getList("FX Technician Booking", { ticket: ticketName })).length, {
        timeout: 10000,
      })
      .toBeGreaterThan(0);
  });
});
