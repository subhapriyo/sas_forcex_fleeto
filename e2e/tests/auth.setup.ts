import { test as setup, expect } from "@playwright/test";
import * as fs from "fs";

/**
 * Logs in once as a demo agent (forcex_fleeto/demo_users.py) and saves the
 * session, so every other test starts already signed in instead of fighting
 * the login form on every run. Needs FLEETO_AGENT_EMAIL / FLEETO_AGENT_PASSWORD
 * in e2e/.env - see .env.example. This is a local dev site (fleeto.localhost);
 * never point this suite at a production or client-facing URL.
 */

const AUTH_FILE = "playwright/.auth/agent.json";

setup("authenticate as a demo agent", async ({ page }) => {
  const email = process.env.FLEETO_AGENT_EMAIL;
  const password = process.env.FLEETO_AGENT_PASSWORD;
  if (!email || !password) {
    throw new Error(
      "FLEETO_AGENT_EMAIL / FLEETO_AGENT_PASSWORD are not set. Copy e2e/.env.example to e2e/.env " +
        "and fill them in (bench --site fleeto.localhost set-password <email> sets the password)."
    );
  }

  await page.goto("/login");
  // The login page also renders a "forgot password" and a "login with email
  // link" form on the same DOM, both with their own email field - #login_email
  // is specifically the sign-in form's.
  await page.locator("#login_email").fill(email);
  await page.locator("#login_password").fill(password);
  // The sign-in form's submit button reads "Continue", not "Log in".
  await page.getByRole("button", { name: /continue/i }).click();

  // A successful login lands on /desk (this account's default workspace,
  // not Helpdesk); wait for it rather than a fixed delay, then confirm the
  // Helpdesk app itself is actually reachable with this session.
  await page.waitForURL(/\/desk/, { timeout: 15000 });

  // Classic Desk embeds the session's CSRF token in its boot JS
  // (frappe/www/desk.py); the REST API helpers (helpers/api.ts) need it to
  // make state-changing calls under this same session without the browser's
  // form-submission protections tripping Frappe's CSRF check.
  const csrfToken = await page.evaluate(() => (window as any).frappe?.csrf_token as string | undefined);
  if (!csrfToken) {
    throw new Error("Could not read window.frappe.csrf_token from /desk - Desk's boot script may have changed shape.");
  }
  fs.mkdirSync("playwright/.auth", { recursive: true });
  fs.writeFileSync("playwright/.auth/csrf.json", JSON.stringify({ csrfToken }));

  await page.goto("/helpdesk/tickets");
  await expect(page).toHaveURL(/\/helpdesk/);

  await page.context().storageState({ path: AUTH_FILE });
});
