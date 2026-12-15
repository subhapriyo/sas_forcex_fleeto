import { APIRequestContext, request as playwrightRequest } from "@playwright/test";
import * as fs from "fs";

/**
 * Thin wrapper over Frappe's REST API. Used for fast, boring setup/teardown -
 * creating the ticket a test needs to already exist, cleaning it up after -
 * so the test itself spends its steps on the behaviour being checked, not on
 * re-walking the New Ticket form every time.
 *
 * Reuses the same signed-in session the UI tests use (playwright/.auth/agent.json)
 * plus the CSRF token auth.setup.ts captured from Desk's boot JS right after
 * login (playwright/.auth/csrf.json) - Frappe requires both the session
 * cookie AND a matching X-Frappe-CSRF-Token on any state-changing request,
 * even ones made outside the browser.
 */

const RESOURCE = "/api/resource";
let apiContext: APIRequestContext | null = null;

async function getApiContext(): Promise<APIRequestContext> {
  if (apiContext) return apiContext;
  const baseURL = process.env.FLEETO_BASE_URL || "http://fleeto.localhost:8000";
  const { csrfToken } = JSON.parse(fs.readFileSync("playwright/.auth/csrf.json", "utf-8"));
  if (!csrfToken) {
    throw new Error("playwright/.auth/csrf.json has no csrfToken - run the 'setup' project first.");
  }
  apiContext = await playwrightRequest.newContext({
    baseURL,
    storageState: "playwright/.auth/agent.json",
    extraHTTPHeaders: { "X-Frappe-CSRF-Token": csrfToken },
  });
  return apiContext;
}

export async function createDoc(
  doctype: string,
  fields: Record<string, unknown>
): Promise<{ name: string }> {
  const ctx = await getApiContext();
  const res = await ctx.post(`${RESOURCE}/${encodeURIComponent(doctype)}`, { data: fields });
  if (!res.ok()) {
    throw new Error(`createDoc(${doctype}) failed: ${res.status()} ${await res.text()}`);
  }
  const body = await res.json();
  return body.data;
}

export async function deleteDoc(doctype: string, name: string): Promise<boolean> {
  const ctx = await getApiContext();
  const res = await ctx.delete(`${RESOURCE}/${encodeURIComponent(doctype)}/${encodeURIComponent(name)}`);
  // Already gone, or never created: fine for a best-effort teardown.
  if (res.ok() || res.status() === 404) return true;
  console.warn(`deleteDoc(${doctype}/${name}) returned ${res.status()}: ${await res.text()}`);
  return false;
}

export async function updateDoc(
  doctype: string,
  name: string,
  fields: Record<string, unknown>
): Promise<void> {
  const ctx = await getApiContext();
  const res = await ctx.put(`${RESOURCE}/${encodeURIComponent(doctype)}/${encodeURIComponent(name)}`, {
    data: fields,
  });
  if (!res.ok()) {
    console.warn(`updateDoc(${doctype}/${name}) returned ${res.status()}: ${await res.text()}`);
  }
}

export async function getList(
  doctype: string,
  filters: Record<string, unknown>,
  fields: string[] = ["name"]
): Promise<Record<string, unknown>[]> {
  const ctx = await getApiContext();
  const params = new URLSearchParams({
    filters: JSON.stringify(filters),
    fields: JSON.stringify(fields),
  });
  const res = await ctx.get(`${RESOURCE}/${encodeURIComponent(doctype)}?${params.toString()}`);
  if (!res.ok()) throw new Error(`getList(${doctype}) failed: ${res.status()} ${await res.text()}`);
  return (await res.json()).data;
}

export async function callMethod(dottedPath: string, args: Record<string, unknown>): Promise<unknown> {
  const ctx = await getApiContext();
  const res = await ctx.post(`/api/method/${dottedPath}`, { data: args });
  if (!res.ok()) {
    throw new Error(`callMethod(${dottedPath}) failed: ${res.status()} ${await res.text()}`);
  }
  return (await res.json()).message;
}

const HELPDESK = "sas_forcex_fleeto.forcex_fleeto.integrations.helpdesk";

/** Walk a Service ticket through its first stages up to Tech Co Replied, the
 * same calls its own "Open Ticket" / "Replied" / ... buttons make - so a
 * test can start from "ready to book" without re-clicking through each one. */
export async function advanceServiceTicketToBookable(ticket: string): Promise<void> {
  for (const stage of ["Open", "Replied", "Assigned to Tech Coordinator", "Tech Co Replied"]) {
    await callMethod(`${HELPDESK}.set_stage`, { ticket, stage });
  }
}

export async function createServiceTicket(
  overrides: Record<string, unknown> = {}
): Promise<{ name: string }> {
  return createDoc("HD Ticket", {
    subject: `E2E Service ${Date.now()}`,
    raised_by: "e2e.customer@example.com",
    description: "Created by the Playwright E2E suite.",
    ticket_type: "Service",
    fx_chassis_no: "MD9E2ETST260000001",
    ...overrides,
  });
}

export async function createWarrantyTicket(
  overrides: Record<string, unknown> = {}
): Promise<{ name: string }> {
  return createDoc("HD Ticket", {
    subject: `E2E Warranty ${Date.now()}`,
    raised_by: "e2e.customer@example.com",
    description: "Created by the Playwright E2E suite.",
    ticket_type: "Warranty",
    fx_claim_for: "Customer Claim",
    fx_chassis_no: "MD9E2ETST260000001",
    ...overrides,
  });
}
