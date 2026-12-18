"""
ForceX Helpdesk (HD Ticket) is the FLEETO service & warranty ticket.

Design (decided by the Helpdesk trial, 05-Nov-2026, helpdesk v1.30.2):
  * Helpdesk changes HD Ticket.status by itself (customer reply re-opens,
    auto-close closes). That status is the CONVERSATION. Our PROCESS stage
    lives in its own field, `fx_stage`, guarded by services/ticket_flow.
    We never touch `status`, Helpdesk never touches `fx_stage`.
  * Only tickets whose HD Ticket Type is "Service" or "Warranty" are FLEETO
    tickets; every other Helpdesk ticket behaves exactly as stock Helpdesk.
  * One ticket can cover several faulty parts of the same vehicle: the
    Claimed Parts table (`fx_parts`, rows of FX Claimed Part). Each part is
    received, inspected and settled on its own; on a warranty claim the
    ticket's stage follows from all its parts (services/claim_parts).
  * Agents move the stages they own by button: the Helpdesk header ("→ <stage>",
    an HD Form Script) or the Desk form (public/js/hd_ticket_fx.js). Stages that
    documents decide (goodwill, inspection, supplier) have no buttons.
    The Helpdesk agent screen cannot show tables, so it shows a one-line parts
    summary and an "Edit parts" button that opens the Desk form.

Wiring (hooks.py):
    doc_events["HD Ticket"]["validate"] -> validate_hd_ticket
    doc_events["HD Ticket"]["on_update"] -> after_save_hd_ticket (stage note in the activity feed)
    doc_events["HD Ticket Status"]["on_update"] -> resync_status_category (audit F3, 15-Dec-2026)
    after_migrate                        -> setup  (fields, types, template, form script)
    doctype_js["HD Ticket"]              -> public/js/hd_ticket_fx.js
"""

from __future__ import annotations

import json

import frappe
from frappe import _
from frappe.utils import cint, escape_html, get_datetime, get_fullname, getdate, now_datetime, nowdate

from sas_forcex_fleeto.forcex_fleeto.services import (
    claim_parts,
    expenses,
    stepper,
    ticket_flow,
    warranty_rules,
    when,
)
from sas_forcex_fleeto.forcex_fleeto.services.constants import (
    ClaimFor,
    PartState,
    Status,
    TicketType,
)
from sas_forcex_fleeto.forcex_fleeto.utils import business_rules, move_ticket, warranty_policy

LANES = {TicketType.SERVICE.value, TicketType.WARRANTY.value}
# Ticket types offered on New Ticket. "Unspecified": CRM decides later (no FLEETO stages until then).
TICKET_TYPES = (*sorted(LANES), "Unspecified")
COMPLAINT_NATURES = ("Service", "Warranty", "PDI", "Transit", "Quality", "Training")
PART_DOCTYPE = "FX Claimed Part"

# ASSUMPTION (decision D3): the MD's goodwill approval is recorded by the Operations Head.
GOODWILL_APPROVER_ROLE = "FX Operations Head"

# Client answer, 16-Dec-2026: "all six FX roles" = the six roles from the FRD deck (slide 4)
# that existed before the 13-Nov Business Partner tiers (FX C&F, FX Distributor, ...) were
# added. These six may see the inline "+" quick-create buttons on HD Ticket.
QUICK_CREATE_ROLES = {"FX CRM", "FX Coordinator", "FX Technical Coordinator",
                      "FX Warranty Service Head", "FX Operations Head", "FX Business Partner"}

# HD Ticket attach field -> evidence key understood by services/warranty_rules
EVIDENCE = {"fx_customer_invoice": "customer_invoice", "fx_distributor_invoice": "distributor_invoice",
            "fx_tally_invoice": "tally_invoice", "fx_component_photo": "component_photo",
            "fx_odometer_photo": "odometer_photo"}

# Claimed Part columns only the system writes (receipt, goodwill decision, inspection, RMA).
PART_SYSTEM_FIELDS = ("state", "warranty_status", "warranty_expires_on", "goodwill_decided_by",
                      "inspection", "settlement_action", "supplier_rma", "credit_note", "replaced_by")


# Shown on an existing ticket only (depends_on): a new ticket has no stage yet, and its parts
# and files are added on the Desk form ("Edit parts & evidence"), which has the uploaders.
# Helpdesk's New Ticket form has no name yet; an existing ticket and the Desk form do.
NOT_ON_NEW_TICKET = "eval:doc.name"
# The call is noted on the Helpdesk ticket itself (no trip to the Desk form) once a service ticket exists.
ON_SERVICE_TICKET = "eval:doc.name && doc.ticket_type=='Service'"


def _f(fieldname, fieldtype, label, after, **kw):
    return {"fieldname": fieldname, "fieldtype": fieldtype, "label": label, "insert_after": after, **kw}


# Each party dropdown lists only customers of its group (customer groups made in install.py).
PARTY_GROUPS = {"fx_distributor": "Distributor", "fx_dealer": "Dealer", "fx_cnf": "C&F"}


def _party_filter(fieldname: str) -> str:
    return json.dumps([["Customer", "customer_group", "=", PARTY_GROUPS[fieldname]]])


# Replaced on screen by Chassis No and Distributor / Dealer / C&F (review 3-Dec, decided 9-Dec).
HIDDEN_OLD_FIELDS = ("fx_business_partner", "fx_vehicle")


CUSTOM_FIELDS = {"HD Ticket": [
    # Its own tab on the Desk form, right after Details (before Helpdesk's SLA tab): without
    # it the FLEETO sections landed inside the SLA tab. "Edit parts & evidence" opens it.
    _f("fx_tab", "Tab Break", "FLEETO", "key"),
    _f("fx_section", "Section Break", "FLEETO Service & Warranty", "fx_tab"),
    _f("fx_stage", "Select", "Stage", "fx_section", options="\n".join(Status.values()), default=Status.DRAFT,
       in_standard_filter=1, in_list_view=1, read_only=1, depends_on=NOT_ON_NEW_TICKET),
    _f("fx_complaint_nature", "Select", "Nature of Service Complaint", "fx_stage",  # CRM fills it once open
       options="\n".join(["", *COMPLAINT_NATURES]), depends_on=NOT_ON_NEW_TICKET),
    _f("fx_claim_for", "Select", "Claim For", "fx_complaint_nature", options="\n".join(["", *ClaimFor.values()])),
    # Hidden (9-Dec): filled from Distributor / Dealer / C&F by Claim For; invoices still use it.
    _f("fx_business_partner", "Link", "Dealer / Distributor", "fx_claim_for", options="Customer", hidden=1),
    _f("fx_distributor", "Link", "Distributor", "fx_business_partner", options="Customer",
       link_filters=_party_filter("fx_distributor")),
    _f("fx_dealer", "Link", "Dealer", "fx_distributor", options="Customer", link_filters=_party_filter("fx_dealer")),
    _f("fx_cnf", "Link", "C&F", "fx_dealer", options="Customer", link_filters=_party_filter("fx_cnf")),
    _f("fx_col1", "Column Break", "", "fx_cnf"),
    # The registry is not complete yet, so the full chassis is typed; the vehicle is linked when found.
    _f("fx_chassis_no", "Data", "Chassis No", "fx_col1"),
    _f("fx_mobile", "Data", "Mobile No", "fx_chassis_no", options="Phone"),
    # Hidden (9-Dec): still filled from the typed Chassis No, so warranty and reports keep working.
    _f("fx_vehicle", "Link", "Vehicle", "fx_mobile", options="FX Vehicle Registry", hidden=1),
    _f("fx_odometer_km", "Int", "Odometer (km)", "fx_vehicle"),
    # one row per faulty part (Helpdesk shows the summary line; the table is edited in Desk)
    _f("fx_parts_section", "Section Break", "Claimed Parts", "fx_odometer_km"),
    _f("fx_parts", "Table", "Claimed Parts", "fx_parts_section", options=PART_DOCTYPE),
    _f("fx_parts_summary", "Small Text", "Parts", "fx_parts", read_only=1, depends_on=NOT_ON_NEW_TICKET),
    # evidence (once per ticket: one invoice, at least one photo)
    _f("fx_ev_section", "Section Break", "Evidence", "fx_parts_summary", collapsible=1),
    _f("fx_customer_invoice", "Attach", "Customer Invoice", "fx_ev_section", depends_on=NOT_ON_NEW_TICKET),
    _f("fx_distributor_invoice", "Attach", "Distributor Invoice", "fx_customer_invoice"),
    _f("fx_tally_invoice", "Attach", "Tally Invoice", "fx_distributor_invoice"),
    _f("fx_ev_col", "Column Break", "", "fx_tally_invoice"),
    _f("fx_component_photo", "Attach Image", "Component Photo", "fx_ev_col", depends_on=NOT_ON_NEW_TICKET),
    _f("fx_odometer_photo", "Attach Image", "Odometer Photo", "fx_component_photo"),
    # tele-triage (Screen 2)
    _f("fx_triage_section", "Section Break", "Tele-Calling Triage", "fx_odometer_photo", collapsible=1,
       depends_on="eval:doc.ticket_type=='Service'"),
    _f("fx_call_channel", "Select", "Call Channel", "fx_triage_section",
       options="\nPhone Call\nWhatsApp Video Call\nDealer Conference", depends_on=ON_SERVICE_TICKET),
    _f("fx_triage_outcome", "Select", "Triage Outcome", "fx_call_channel",
       options="\nResolved Remotely\nEscalate to Field Technician\nSend Component to Factory",
       depends_on=ON_SERVICE_TICKET),
    _f("fx_triage_checks", "Table", "Checklist", "fx_triage_outcome", options="FX Triage Check"),
    # dispatch (inspection, RMA and credit note links now live on each part row)
    _f("fx_settle_section", "Section Break", "Dispatch", "fx_triage_checks", collapsible=1),
    _f("fx_delivery_note", "Link", "FOC / Warranty Challan", "fx_settle_section", options="Delivery Note", read_only=1),
    _f("fx_advance_warranty_claim_invoice", "Data", "Advance Warranty Claim Invoice", "fx_delivery_note"),
    # who moved the ticket to each stage, and when (review sheet: User/Date/Time per stage)
    _f("fx_log_section", "Section Break", "Stage History", "fx_advance_warranty_claim_invoice", collapsible=1),
    _f("fx_stage_log", "Table", "Stage History", "fx_log_section", options="FX Stage Log", read_only=1),
    _f("fx_demo_key", "Data", "Demo key", "fx_stage_log", hidden=1, read_only=1),
]}

# The one-part fields these parts rows replaced; patches/move_parts_to_table.py moves
# their data into a row and then removes them.
RETIRED_FIELDS = ("fx_component_type", "fx_component_serial", "fx_warranty_status", "fx_warranty_expires_on",
                  "fx_override_reason", "fx_goodwill_requested", "fx_goodwill_approved_by",
                  "fx_inspection", "fx_supplier_rma", "fx_settle_col", "fx_credit_note")

# HD Ticket Template "Default", in this order: Helpdesk's New Ticket form and the ticket's
# details panel both show these. Ticket Type, Customer and Priority are Helpdesk's own fields:
# on the template they also appear on New Ticket (Helpdesk adds them to the panel only).
TEMPLATE_FIELDS = ["ticket_type", "customer", "priority", "fx_claim_for", "fx_distributor", "fx_dealer", "fx_cnf",
                   "fx_chassis_no", "fx_mobile", "fx_odometer_km", "fx_stage", "fx_complaint_nature",
                   "fx_call_channel", "fx_triage_outcome", "fx_parts_summary",
                   "fx_customer_invoice", "fx_component_photo"]
# Customer is optional (review 3-Dec): an in-store dealer or distributor claim has no customer.
TEMPLATE_REQUIRED = {"ticket_type", "fx_chassis_no"}
AGENTS_ONLY = {"ticket_type", "customer", "priority"}
HIDE_FROM_CUSTOMER = {"fx_stage"}

FORM_SCRIPT_NAME = "FLEETO stage actions"                 # existing tickets: stage buttons
NEW_PAGE_SCRIPT_NAME = "FLEETO stage actions (New Ticket)"  # New Ticket page: "+ New vehicle"
# Helpdesk form-script contract (helpdesk/desk/src/composables/formCustomisation.ts):
#   the script defines setupForm(ctx) -> {actions}; ctx = {doc, call, toast, ...}; it may be async.
#   Actions WITHOUT `group` render as plain header buttons wired with @click="action.onClick()".
#   We use those on purpose: on Helpdesk 1.30 (frappe-ui 1.0.0-beta.24) a grouped dropdown
#   item ("Stage: X" menu) rendered fine but its onClick never fired when tested on the
#   bench, so no request reached the server. Re-test before switching back to a dropdown.
#   "Parts & evidence" opens a panel on the same Helpdesk page (public/js/fleeto_helpdesk.js).

# What the stage buttons say: an action, in plain words (review 3-Dec: "like any web application").
STAGE_ACTION_LABELS = {
    Status.OPEN: "Open Ticket", Status.REPLIED: "Mark as Replied",
    Status.ASSIGNED_TECH_CO: "Assign to Tech Coordinator", Status.TECH_CO_REPLIED: "Tech Coordinator Replied",
    Status.RESOLVED: "Mark as Resolved",
    Status.FEEDBACK_PENDING: "Ask for Feedback", Status.CLOSED: "Close Ticket", Status.REJECTED: "Reject Claim",
    Status.MATERIAL_RECEIVED: "Material Received", Status.READY_TO_DISPATCH: "Ready to Dispatch",
    Status.DISPATCHED: "Mark as Dispatched", Status.DELIVERED: "Mark as Delivered",
    Status.CREDIT_NOTE_PENDING: "Credit Note Pending",
}
STAGE_ACTION_LABELS = {str(k): v for k, v in STAGE_ACTION_LABELS.items()}

# Minimal, responsive "create one record and get back to the ticket" popup (client ask,
# 15-Dec-2026: no trip to another page, just enough fields to create the record, the rest
# editable later from the full form). Vanilla DOM - the Helpdesk portal is a standalone Vue
# app with no frappe.ui.Dialog or similar available to a form script (checked in the browser:
# window.frappe here only carries PulseClient).
QUICK_CREATE_POPUP = """
function fxFindFormField({ name, label }) {
  // New Ticket's field grid tags every row with data-fieldname - a stable hook, and the one we
  // prefer. The existing-ticket sidebar panel does not carry that attribute, so there we fall
  // back to the visible label text; that text is trimmed of a trailing "*" first, because a
  // required field's asterisk is rendered into the SAME text node as the label itself ("Chassis
  // No *"), not as a separate element - matching the bare label missed every required field on
  // New Ticket (bug found 15-Dec-2026, live-browser check), even though the same lookup worked
  // fine on the sidebar panel, whose label never carries one.
  const byFieldname = document.querySelector(
    `[data-fieldname="${name}"] input, [data-fieldname="${name}"] textarea`);
  if (byFieldname) return byFieldname;
  const leaf = Array.from(document.querySelectorAll("body *"))
    .find((el) => el.children.length === 0 && el.textContent.trim().replace(/\s*\*$/, "") === label);
  if (!leaf) return null;
  let node = leaf;
  for (let i = 0; i < 6 && node; i++) {
    const field = node.parentElement && node.parentElement.querySelector("input, textarea");
    if (field) return field;
    node = node.parentElement;
  }
  return null;
}
function fxSetNativeValue(el, value) {
  const setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, "value").set;
  setter.call(el, value);
  el.dispatchEvent(new Event("input", { bubbles: true }));
}
function fillInForm(field_, value) {
  // Client ask, 15-Dec-2026: after a vehicle quick-create saves, put the chassis straight
  // into the Chassis No field - a plain textbox - instead of leaving the user to type it again.
  const field = fxFindFormField(field_);
  if (field) fxSetNativeValue(field, value);
}
function selectInForm(field_, value) {
  // Client ask, 15-Dec-2026: after a quick-create saves, fetch the latest list and select
  // the one just created in its own field, instead of leaving the user to find and pick it
  // by hand. The field is a live-search combobox (fresh query on every keystroke), so
  // typing the name both re-fetches the list and surfaces the new record in it.
  // Widened 10 x 150ms (1.5s) to 20 x 200ms (4s) - audit found 16-Dec-2026 that the
  // combobox's own list refresh does not always land inside the old, shorter window, so the
  // name was typed into the field but never got highlighted/selected in the dropdown.
  const field = fxFindFormField(field_);
  if (!field) return;
  field.focus();
  fxSetNativeValue(field, value);
  const tryClick = (attemptsLeft) => {
    const option = Array.from(document.querySelectorAll('[role="option"]'))
      .find((o) => o.textContent.trim() === value);
    if (option) { option.click(); return; }
    if (attemptsLeft > 0) setTimeout(() => tryClick(attemptsLeft - 1), 200);
  };
  tryClick(20);
}
function fxAddQuickCreateButton({ name, label, title, onClick }, attemptsLeft) {
  // client ask, 16-Dec-2026: a "+" beside the field itself instead of two header buttons.
  // New Ticket's field grid can still be mounting when setupForm first runs, so this retries
  // on the same schedule selectInForm already uses, rather than giving up after one miss.
  if (attemptsLeft === undefined) attemptsLeft = 20;
  const field = fxFindFormField({ name, label });
  if (!field) {
    if (attemptsLeft > 0) setTimeout(() => fxAddQuickCreateButton({ name, label, title, onClick }, attemptsLeft - 1), 200);
    return;
  }
  const wrap = field.closest("[data-fieldname]") || field.parentElement;
  // Idempotent: setupForm can run again on the same page (e.g. a stage-change reload), and
  // must not stack a second "+" beside a field it already handled.
  if (!wrap || wrap.dataset.fxQuickCreate) return;
  wrap.dataset.fxQuickCreate = "1";
  wrap.style.display = "flex";
  wrap.style.alignItems = "center";
  wrap.style.gap = "6px";
  field.style.flex = "1";
  field.style.minWidth = "0";
  const btn = document.createElement("button");
  btn.type = "button";
  btn.title = title;
  btn.textContent = "+";
  btn.style.cssText = "flex:none;width:26px;height:26px;border-radius:999px;border:1px solid #2563eb;"
    + "background:#fff;color:#2563eb;font-size:16px;line-height:1;cursor:pointer;";
  btn.onclick = onClick;
  wrap.appendChild(btn);
}
function quickCreatePopup({ title, label, placeholder, doctype, fieldname, extraFields, selectInFormField, fillInFormField, call, toast }) {
  const overlay = document.createElement("div");
  overlay.style.cssText = "position:fixed;inset:0;z-index:9999;display:flex;align-items:center;"
    + "justify-content:center;padding:16px;background:rgba(15,23,42,.45);"
    + "font-family:inherit;animation:fxFadeIn .12s ease-out;";
  overlay.innerHTML = `
    <style>
      @keyframes fxFadeIn { from { opacity: 0 } to { opacity: 1 } }
      @keyframes fxPopIn { from { opacity: 0; transform: translateY(6px) scale(.98) } to { opacity: 1; transform: none } }
      .fx-qc-card { width: 100%; max-width: 360px; background: #fff; border-radius: 14px;
        padding: 24px; box-shadow: 0 20px 48px rgba(15,23,42,.22); animation: fxPopIn .15s ease-out; }
      .fx-qc-title { font-size: 15px; font-weight: 600; color: #0f172a; margin: 0 0 18px; }
      .fx-qc-label { display: block; font-size: 12px; font-weight: 500; color: #64748b;
        margin-bottom: 6px; }
      .fx-qc-input { display: block; width: 100%; box-sizing: border-box; padding: 9px 12px;
        font-size: 14px; border: 1px solid #d8dee8; border-radius: 8px; outline: none;
        transition: border-color .12s, box-shadow .12s; }
      .fx-qc-input:focus { border-color: #2563eb; box-shadow: 0 0 0 3px rgba(37,99,235,.12); }
      .fx-qc-row { display: flex; justify-content: flex-end; gap: 10px; margin-top: 20px; }
      .fx-qc-btn { padding: 8px 16px; font-size: 13px; font-weight: 500; border-radius: 8px;
        border: 1px solid transparent; cursor: pointer; }
      .fx-qc-btn-cancel { background: #fff; border-color: #d8dee8; color: #334155; }
      .fx-qc-btn-cancel:hover { background: #f8fafc; }
      .fx-qc-btn-save { background: #2563eb; color: #fff; }
      .fx-qc-btn-save:hover { background: #1d4ed8; }
      @media (max-width: 420px) { .fx-qc-card { max-width: 100%; padding: 20px; } }
    </style>
    <div class="fx-qc-card" role="dialog" aria-modal="true">
      <p class="fx-qc-title">${title}</p>
      <label class="fx-qc-label">${label}</label>
      <input class="fx-qc-input" type="text" placeholder="${placeholder || ""}" />
      <div class="fx-qc-row">
        <button type="button" class="fx-qc-btn fx-qc-btn-cancel">Cancel</button>
        <button type="button" class="fx-qc-btn fx-qc-btn-save">Save</button>
      </div>
    </div>`;
  document.body.appendChild(overlay);
  const input = overlay.querySelector(".fx-qc-input");
  const saveBtn = overlay.querySelector(".fx-qc-btn-save");
  // close() is reached from four places (Escape, backdrop click, Cancel, a successful Save) -
  // the keydown listener must come off on every one of them, not just Escape, or Helpdesk (a
  // single-page app) builds up one stray "Escape" listener on document per popup a shift opens
  // and doesn't dismiss with the Escape key itself (bug found 15-Dec-2026, code audit).
  const onKey = (e) => { if (e.key === "Escape") close(); };
  document.addEventListener("keydown", onKey);
  const close = () => { document.removeEventListener("keydown", onKey); overlay.remove(); };
  overlay.addEventListener("click", (e) => { if (e.target === overlay) close(); });
  const noun = title.replace(/^New |^Add /, "");
  const already = (value) => noun + ' "' + value + '" already exists - pick it from the list above instead.';
  const resetButton = () => { saveBtn.disabled = false; saveBtn.textContent = "Save"; };
  const doInsert = (value) =>
    call("frappe.client.insert", { doc: { doctype, [fieldname]: value, ...extraFields } })
      .then(() => {
        toast.success(noun + " created");
        close();
        if (selectInFormField) selectInForm(selectInFormField, value);
        if (fillInFormField) fillInForm(fillInFormField, value);
      })
      .catch((e) => {
        const msg = (e && (e.messages && e.messages[0])) || (e && e.message) || "";
        toast.error(/already exists/i.test(msg) ? already(value) : (msg || "Could not save"));
        resetButton();
      });
  const save = () => {
    // Enter fires save() straight from the input's own keydown listener, bypassing the button's
    // disabled state - two fast Enter presses before the first request returns could otherwise
    // insert the record twice (bug found 15-Dec-2026, code audit).
    if (saveBtn.disabled) return;
    const value = input.value.trim();
    if (!value) { input.focus(); return; }
    saveBtn.disabled = true;
    saveBtn.textContent = "Checking...";
    // Client ask: check for a duplicate before saving, instead of a raw error if one exists.
    call("frappe.client.get_list", { doctype, filters: { [fieldname]: value, ...extraFields }, fields: ["name"], limit_page_length: 1 })
      .then((existing) => {
        if (existing && existing.length) { toast.error(already(value)); resetButton(); return; }
        saveBtn.textContent = "Saving...";
        return doInsert(value);
      })
      .catch(() => { saveBtn.textContent = "Saving..."; return doInsert(value); });
  };
  saveBtn.onclick = save;
  overlay.querySelector(".fx-qc-btn-cancel").onclick = close;
  input.addEventListener("keydown", (e) => { if (e.key === "Enter") save(); });
  input.focus();
}
function fxShowInvoiceHierarchy(rows) {
  // client ask, 16-Dec-2026: read-only popup for "View Invoice Hierarchy" - same overlay/
  // Escape/backdrop-close pattern as quickCreatePopup above, but no input or Save (nothing
  // here is editable - it is a read-only view of FX Vehicle Registry's invoice chain).
  const overlay = document.createElement("div");
  overlay.style.cssText = "position:fixed;inset:0;z-index:9999;display:flex;align-items:center;"
    + "justify-content:center;padding:16px;background:rgba(15,23,42,.45);"
    + "font-family:inherit;animation:fxFadeIn .12s ease-out;";
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" }[c]));
  const rowsHtml = (rows && rows.length)
    ? rows.map((r) => '<tr><td style="padding:8px 10px;color:#334155;">' + esc(r.label) + "</td>"
        + '<td style="padding:8px 10px;color:#0f172a;font-weight:500;">' + esc(r.invoice_no) + "</td>"
        + '<td style="padding:8px 10px;color:#64748b;white-space:nowrap;">' + esc(r.invoice_date || "") + "</td></tr>").join("")
    : '<tr><td colspan="3" style="padding:10px;color:#64748b;">No invoices recorded for this vehicle yet.</td></tr>';
  overlay.innerHTML = `
    <style>
      .fx-ih-card { width: 100%; max-width: 440px; background: #fff; border-radius: 14px;
        padding: 24px; box-shadow: 0 20px 48px rgba(15,23,42,.22); animation: fxPopIn .15s ease-out; }
      .fx-ih-title { font-size: 15px; font-weight: 600; color: #0f172a; margin: 0 0 14px; }
      .fx-ih-table { width: 100%; border-collapse: collapse; font-size: 13px; }
      .fx-ih-table tr + tr { border-top: 1px solid #eef1f6; }
      .fx-ih-row { display: flex; justify-content: flex-end; margin-top: 18px; }
      .fx-ih-btn { padding: 8px 16px; font-size: 13px; font-weight: 500; border-radius: 8px;
        border: 1px solid #d8dee8; background: #fff; color: #334155; cursor: pointer; }
      .fx-ih-btn:hover { background: #f8fafc; }
      @media (max-width: 420px) { .fx-ih-card { max-width: 100%; padding: 20px; } }
    </style>
    <div class="fx-ih-card" role="dialog" aria-modal="true">
      <p class="fx-ih-title">Invoice Hierarchy</p>
      <table class="fx-ih-table">${rowsHtml}</table>
      <div class="fx-ih-row"><button type="button" class="fx-ih-btn">Close</button></div>
    </div>`;
  document.body.appendChild(overlay);
  const onKey = (e) => { if (e.key === "Escape") close(); };
  document.addEventListener("keydown", onKey);
  const close = () => { document.removeEventListener("keydown", onKey); overlay.remove(); };
  overlay.addEventListener("click", (e) => { if (e.target === overlay) close(); });
  overlay.querySelector(".fx-ih-btn").onclick = close;
}
"""

FORM_SCRIPT = """
__QUICK_CREATE_POPUP__
async function setupForm({ doc, call, toast }) {
  const api = "sas_forcex_fleeto.forcex_fleeto.integrations.helpdesk.";
  // client ask, 16-Dec-2026: a "+" beside each field itself (Customer, Distributor, Dealer,
  // C&F, Chassis No) instead of the two header buttons - available on New Ticket and on an
  // existing ticket alike, since none of these five fields is gated by ticket_type the way
  // the stage-action buttons below are. Checked once, before any button is added, so a role
  // without create rights sees no button at all rather than one that throws on click.
  const mayQuickCreate = await call(api + "can_quick_create");
  const addInlineQuickCreateButtons = () => {
    if (!mayQuickCreate) return;
    fxAddQuickCreateButton({ name: "customer", label: "Customer", title: "Add Customer",
      onClick: () => quickCreatePopup({
        title: "Add Customer", label: "Customer Name", placeholder: "e.g. Suhana Motors",
        // HD Ticket.customer links to HD Customer (Helpdesk's own customer/org doctype), not
        // to plain ERPNext Customer - inserting into Customer left new entries invisible to
        // the Customers list and to this very field's dropdown (bug found 16-Dec-2026,
        // live-browser + doctype audit). HD Customer.after_insert() still auto-creates the
        // linked ERPNext Customer.
        doctype: "HD Customer", fieldname: "customer_name",
        selectInFormField: { name: "customer", label: "Customer" }, call, toast }) });
    fxAddQuickCreateButton({ name: "fx_distributor", label: "Distributor", title: "Add Distributor",
      onClick: () => quickCreatePopup({
        title: "Add Distributor", label: "Customer Name", placeholder: "e.g. Suhana Motors",
        doctype: "Customer", fieldname: "customer_name", extraFields: { customer_group: "Distributor" },
        selectInFormField: { name: "fx_distributor", label: "Distributor" }, call, toast }) });
    fxAddQuickCreateButton({ name: "fx_dealer", label: "Dealer", title: "Add Dealer",
      onClick: () => quickCreatePopup({
        title: "Add Dealer", label: "Customer Name", placeholder: "e.g. Suhana Motors",
        doctype: "Customer", fieldname: "customer_name", extraFields: { customer_group: "Dealer" },
        selectInFormField: { name: "fx_dealer", label: "Dealer" }, call, toast }) });
    fxAddQuickCreateButton({ name: "fx_cnf", label: "C&F", title: "Add C&F",
      onClick: () => quickCreatePopup({
        title: "Add C&F", label: "Customer Name", placeholder: "e.g. Suhana Motors",
        doctype: "Customer", fieldname: "customer_name", extraFields: { customer_group: "C&F" },
        selectInFormField: { name: "fx_cnf", label: "C&F" }, call, toast }) });
    fxAddQuickCreateButton({ name: "fx_chassis_no", label: "Chassis No", title: "Add Vehicle",
      onClick: () => quickCreatePopup({
        title: "New Vehicle", label: "Chassis No", placeholder: "e.g. MD9DEMXX260000001",
        doctype: "FX Vehicle Registry", fieldname: "chassis_no",
        fillInFormField: { name: "fx_chassis_no", label: "Chassis No" }, call, toast }) });
  };
  addInlineQuickCreateButtons();
  // client ask, 16-Dec-2026: Model/Colour shown next to Chassis No once it resolves to a
  // known vehicle in Konnect - auto-populated, never typed. Same polling pattern as the "+"
  // buttons above (New Ticket\'s field grid can still be mounting when this first runs), and
  // the same idempotency guard, so a stage-change reload does not stack a second line.
  const showVehicleSummary = () => {
    const field = fxFindFormField({ name: "fx_chassis_no", label: "Chassis No" });
    if (!field) { setTimeout(showVehicleSummary, 200); return; }
    if (field.dataset.fxVehicleSummary) return;
    field.dataset.fxVehicleSummary = "1";
    const info = document.createElement("div");
    info.style.cssText = "font-size:12px;color:#6b7280;margin-top:2px;";
    const wrap = field.closest("[data-fieldname]") || field.parentElement;
    (wrap.parentElement || wrap).appendChild(info);
    const refresh = () => {
      const chassis = (field.value || "").trim();
      if (!chassis) { info.textContent = ""; return; }
      call(api + "vehicle_summary", { chassis_no: chassis }).then((v) => {
        info.textContent = v && v.model ? "Model: " + v.model + (v.colour ? " \u00b7 Colour: " + v.colour : "") : "";
      }).catch(() => { info.textContent = ""; });
    };
    field.addEventListener("blur", refresh);
    refresh();
  };
  showVehicleSummary();
  // client ask, 16-Dec-2026: "View Invoice Hierarchy" beside Chassis No - same polling/
  // idempotency pattern as the Model/Colour line above, and available on New Ticket and an
  // existing ticket alike (not gated by ticket_type, matching showVehicleSummary's placement).
  const showInvoiceHierarchyLink = () => {
    const field = fxFindFormField({ name: "fx_chassis_no", label: "Chassis No" });
    if (!field) { setTimeout(showInvoiceHierarchyLink, 200); return; }
    if (field.dataset.fxInvoiceHierarchy) return;
    field.dataset.fxInvoiceHierarchy = "1";
    const link = document.createElement("button");
    link.type = "button";
    link.textContent = "View Invoice Hierarchy";
    link.style.cssText = "font-size:12px;color:#2563eb;background:none;border:none;padding:0;"
      + "margin-top:2px;cursor:pointer;text-decoration:underline;display:block;";
    const wrap = field.closest("[data-fieldname]") || field.parentElement;
    (wrap.parentElement || wrap).appendChild(link);
    link.onclick = () => {
      const chassis = (field.value || "").trim();
      if (!chassis) return;
      call(api + "invoice_hierarchy", { chassis_no: chassis })
        .then((rows) => fxShowInvoiceHierarchy(rows || []))
        .catch(() => toast.error("Could not load invoice hierarchy"));
    };
  };
  showInvoiceHierarchyLink();
  if (doc && !doc.name) return { actions: [] };
  if (!doc || !["Service", "Warranty"].includes(doc.ticket_type)) return { actions: [] };
  const LABELS = __LABELS__;
  const next = await call(api + "next_stages", { ticket: doc.name });
  const run = (method, args, ok) =>
    call(api + method, args)
      .then(() => { toast.success(ok); window.location.reload(); })
      .catch((e) => toast.error((e && (e.messages && e.messages[0])) || (e && e.message) || "Not allowed"));
  const actions = (next || []).map((stage) => ({
    label: LABELS[stage] || stage,
    onClick: () => stage === "Material Received"
      ? run("receive_material", { ticket: doc.name }, "Material received")
      : run("set_stage", { ticket: doc.name, stage }, "Moved to " + stage),
  }));
  // Parts, evidence and linked documents open in a panel on this page (public/js/fleeto_helpdesk.js).
  // Warranty-only (client flagged, 16-Dec-2026): the FRD's process-flow diagram puts the whole
  // parts/material-inspection/supplier-return chain on the Warranty lane only - the Service lane
  // never touches it, and the claim panel itself only ever draws parts for a Warranty claim. A
  // Service ticket showing this button anyway opened an empty, confusing panel.
  if (doc.ticket_type === "Warranty") {
    actions.push({ label: "Parts & evidence", onClick: () => window.fxClaimPanel
      ? window.fxClaimPanel(doc.name) : toast.error("Reload the page to open Parts & evidence") });
  }
  return { actions };
}
""".replace("__LABELS__", json.dumps(STAGE_ACTION_LABELS)).replace("__QUICK_CREATE_POPUP__", QUICK_CREATE_POPUP.strip())



def form_script_records() -> list[dict]:
    """The HD Form Script records setup() keeps in place, one per Helpdesk page.

    Helpdesk v16.2.2 sends a script to the New Ticket page only if apply_on_new_page is 1,
    and to an existing ticket only if it is 0 (before, 1 meant "both"). FORM_SCRIPT handles
    both pages itself, so the same script is saved twice. Pure, so it is unit-tested."""
    base = {"dt": "HD Ticket", "apply_to": "Form", "enabled": 1, "script": FORM_SCRIPT.strip()}
    return [{"name": FORM_SCRIPT_NAME, "apply_on_new_page": 0, **base},
            {"name": NEW_PAGE_SCRIPT_NAME, "apply_on_new_page": 1, **base}]


# Columns of an HD Ticket Template Field row that we carry over when re-ordering the rows.
_TEMPLATE_ROW_KEYS = ("fieldname", "required", "hide_from_customer", "visible_to",
                      "editable_after_creation", "placeholder", "url_method")


def ordered_template_rows(rows: list[dict]) -> list[dict]:
    """The Default template's rows as they should be: FLEETO's fields first in TEMPLATE_FIELDS
    order (added if missing), Ticket Type and Customer required, Ticket Type / Customer / Priority
    for agents only, then any other rows the site added, unchanged. Retired fields are dropped.
    Pure: works on plain dicts, so it is unit-tested without a site."""
    rows = [r for r in rows if r.get("fieldname") not in RETIRED_FIELDS + HIDDEN_OLD_FIELDS]
    by_name = {r["fieldname"]: r for r in rows}
    ours = []
    for fn in TEMPLATE_FIELDS:
        row = dict(by_name.get(fn) or {"fieldname": fn, "hide_from_customer": int(fn in HIDE_FROM_CUSTOMER)})
        row["required"] = int(fn in TEMPLATE_REQUIRED)
        if fn in AGENTS_ONLY:  # the customer portal's own New Ticket form stays as it was
            row["hide_from_customer"] = 1
            row["visible_to"] = "Agents"
        ours.append(row)
    others = [r for r in rows if r["fieldname"] not in TEMPLATE_FIELDS]
    return [{k: r.get(k) for k in _TEMPLATE_ROW_KEYS if r.get(k) is not None} for r in ours + others]


def lane(doc) -> str | None:
    return doc.ticket_type if doc.get("ticket_type") in LANES else None


# ==========================================================================
# doc_events
# ==========================================================================
def validate_hd_ticket(doc, method=None):
    """One hook = every rule. Runs for Helpdesk UI, Desk, API, and our own code."""
    t = lane(doc)
    if not t:
        return  # not a FLEETO ticket: stock Helpdesk
    doc.fx_stage = doc.get("fx_stage") or Status.DRAFT
    _link_vehicle(doc)
    _fill_credit_party(doc)
    before = doc.get_doc_before_save()
    old = before.get("fx_stage") if before else None

    _keep_system_part_fields(doc, before)
    for part in doc.get("fx_parts") or []:
        _match_and_warranty(doc, part)  # refresh warranty first: the gate below depends on it
    doc.fx_parts_summary = _summary(doc.get("fx_parts") or [])

    with business_rules("Invalid stage change"):
        ticket_flow.assert_transition(t, old, doc.fx_stage)
        ticket_flow.check_warranty_gate(old, doc.fx_stage, in_warranty=_in_warranty(doc),
                                        may_approve_goodwill=_may_approve_goodwill())
        ticket_flow.check_expense_gate(old, doc.fx_stage, expense_approved=_expense_approved(doc, old))
    _documents_drive_their_stages(doc, t, old)
    _evidence_gate(doc, t, old)
    _log_stage(doc, old)
    _mirror_stage_in_status(doc)


def _mirror_stage_in_status(doc):
    """The stage is the one source of truth; Helpdesk's status button just mirrors it.

    Helpdesk works out status_category in its own before_validate and keeps it unless it is
    blank, so it is set here too: the SLA, resolution date and feedback mail read the category.
    """
    status = ticket_flow.helpdesk_status(doc.fx_stage)
    if doc.status != status:
        doc.status = status
        doc.status_category = frappe.get_cached_value("HD Ticket Status", status, "category") or doc.status_category


def resync_status_category(doc, method=None):
    """A ticket's status_category is only ever set when ITS status changes (_mirror_stage_in_status
    above, and Helpdesk's own before_validate); editing the category on HD Ticket Status leaves
    every ticket already sitting in that status with the old one until it next moves (audit F3,
    15-Dec-2026 - patches/sync_status_categories.py fixed this once, but only once).

    Hooked on HD Ticket Status's on_update: when the category actually changed, every ticket
    whose status is this one is updated in a single bulk UPDATE (cheap, and nothing else about
    the ticket - its stage, its modified date - changes).
    """
    before = doc.get_doc_before_save()
    if not before or before.category == doc.category:
        return
    frappe.db.set_value("HD Ticket", {"status": doc.name}, "status_category", doc.category, update_modified=False)


def _keep_system_part_fields(doc, before):
    """Part states and settlement links are written only by the system (receipt, goodwill,
    inspection, RMA), straight to the database. A form saved from an older copy, or an API
    client, must not wind them back: keep what the database has; new rows start as New.
    A part that has already moved on cannot be removed from the claim."""
    saved = {p.name: p for p in (before.get("fx_parts") if before else [])}
    for part in doc.get("fx_parts") or []:
        old_part = saved.pop(part.name, None)
        for field in PART_SYSTEM_FIELDS:
            part.set(field, old_part.get(field) if old_part else None)
        part.state = part.state or PartState.NEW
    for gone in saved.values():
        if gone.state != PartState.NEW:
            frappe.throw(_("Part {0} is already {1}; it cannot be removed from the claim.")
                         .format(gone.serial_no, gone.state))


def _documents_drive_their_stages(doc, t, old):
    """Goodwill, inspection and supplier stages move only through their documents."""
    if (t == TicketType.WARRANTY and old in ticket_flow.DOCUMENT_DRIVEN and doc.fx_stage != old
            and not doc.flags.fx_stage_by_system):
        frappe.throw(_("At '{0}' the claim moves on through goodwill decisions, inspections and supplier "
                       "returns, not by hand.").format(old), title=_("Invalid stage change"))
    if (t == TicketType.SERVICE and doc.fx_stage in ticket_flow.SERVICE_DOCUMENT_MOVES and doc.fx_stage != old
            and not doc.flags.fx_stage_by_system):
        how = {Status.VISIT_SCHEDULED: _("book a technician on the Technician Board"),
               Status.VISITED: _("submit the job card"),
               Status.JOB_EXPENSE: _("send the job expense for approval")}[doc.fx_stage]
        frappe.throw(_("To move to '{0}', {1}.").format(doc.fx_stage, how), title=_("Invalid stage change"))


def normalise_chassis(value) -> str:
    """Chassis numbers as typed by people: any case, spaces or dashes. Stored without them."""
    return "".join(ch for ch in (value or "") if ch.isalnum()).upper()


def _link_vehicle(doc):
    """Keep the typed chassis and the Vehicle link in step: fill one from the other."""
    if doc.get("fx_chassis_no"):
        doc.fx_chassis_no = normalise_chassis(doc.fx_chassis_no)
        if not doc.get("fx_vehicle") and frappe.db.exists("FX Vehicle Registry", doc.fx_chassis_no):
            doc.fx_vehicle = doc.fx_chassis_no
    elif doc.get("fx_vehicle"):
        doc.fx_chassis_no = doc.fx_vehicle


def _fill_credit_party(doc):
    """The hidden Dealer / Distributor field feeds credit notes and FOC challans (accounting.py).
    Keep it in step with the party fields; an older ticket with only that field set is left alone."""
    party = warranty_rules.credit_party(doc.get("fx_claim_for"), dealer=doc.get("fx_dealer"),
                                        distributor=doc.get("fx_distributor"), cnf=doc.get("fx_cnf"))
    if party:
        doc.fx_business_partner = party


def resolve_ticket_vehicle(ticket: str) -> str | None:
    """The ticket's vehicle, for callers outside validate() - credit notes and FOC challans
    (accounting.py), the WhatsApp booking alert, material inspection and the registry.

    fx_vehicle if a normal save already filled it (_link_vehicle does that); otherwise worked
    out the same way, from the typed Chassis No. A ticket written straight to the database, or
    brought in by an import, with only Chassis No set would otherwise read as vehicle-less to
    every one of those callers (audit F4, 15-Dec-2026)."""
    t = frappe.db.get_value("HD Ticket", ticket, ["fx_vehicle", "fx_chassis_no"], as_dict=True)
    if not t:
        return None
    if t.fx_vehicle:
        return t.fx_vehicle
    chassis = normalise_chassis(t.fx_chassis_no)
    return chassis if chassis and frappe.db.exists("FX Vehicle Registry", chassis) else None


def resolve_ticket_party(ticket: str) -> str | None:
    """The ticket's Dealer / Distributor / C&F party, for the same outside callers:
    fx_business_partner if a normal save already filled it (_fill_credit_party does that),
    otherwise worked out the same way, from Claim For and the Distributor / Dealer / C&F
    fields (audit F4, 15-Dec-2026)."""
    t = frappe.db.get_value("HD Ticket", ticket, ["fx_business_partner", "fx_claim_for", "fx_dealer",
                                                  "fx_distributor", "fx_cnf"], as_dict=True)
    if not t:
        return None
    return t.fx_business_partner or warranty_rules.credit_party(
        t.fx_claim_for, dealer=t.fx_dealer, distributor=t.fx_distributor, cnf=t.fx_cnf)


@frappe.whitelist()
def can_quick_create() -> bool:
    """May this user see the inline "+" quick-create buttons on HD Ticket (16-Dec-2026 scope)?
    Checked once by setupForm before any button is rendered - a hidden button that would just
    throw PermissionError on click is worse than no button at all."""
    if frappe.session.user == "Administrator":
        return True
    return bool(set(frappe.get_roles()) & (QUICK_CREATE_ROLES | {"System Manager"}))


@frappe.whitelist()
def vehicle_summary(chassis_no: str) -> dict:
    """Model and Colour for the Chassis No field on the Helpdesk sidebar (client ask,
    16-Dec-2026 - FRD's auto-populated Model/Color on the Warranty Ticket screen). Read-only
    lookup against FX Vehicle Registry, already populated by the Konnect sync - no new data."""
    chassis = normalise_chassis(chassis_no)
    if not chassis:
        return {}
    return frappe.db.get_value("FX Vehicle Registry", chassis, ["model", "colour"], as_dict=True) or {}


@frappe.whitelist()
def invoice_hierarchy(chassis_no: str) -> list[dict]:
    """Konnect -> Primary invoice chain for the "View Invoice Hierarchy" button on the
    Helpdesk sidebar (client ask, 16-Dec-2026 - FRD's Warranty Ticket screen). Read-only,
    ordered from the sale record (Konnect) up through the supply chain to the Primary invoice;
    a level with no invoice number recorded is left out rather than shown as a blank row -
    client confirmed "all 5, skip blanks", 16-Dec-2026."""
    chassis = normalise_chassis(chassis_no)
    if not chassis:
        return []
    v = frappe.db.get_value(
        "FX Vehicle Registry",
        chassis,
        [
            "konnect_invoice_no", "konnect_invoice_date",
            "showroom_invoice_no", "invoice_date",
            "dist_invoice_no", "dist_invoice_date",
            "cnf_invoice_no", "cnf_invoice_date",
            "primary_invoice_no", "primary_invoice_date",
        ],
        as_dict=True,
    )
    if not v:
        return []
    levels = [
        ("Konnect Invoice", v.konnect_invoice_no, v.konnect_invoice_date),
        ("Customer Invoice", v.showroom_invoice_no, v.invoice_date),
        ("Distributor Invoice", v.dist_invoice_no, v.dist_invoice_date),
        ("C&F Invoice", v.cnf_invoice_no, v.cnf_invoice_date),
        ("Primary Invoice", v.primary_invoice_no, v.primary_invoice_date),
    ]
    return [
        {
            "label": label,
            "invoice_no": no,
            "invoice_date": frappe.utils.formatdate(date) if date else None,
        }
        for label, no, date in levels
        if no
    ]


@frappe.whitelist()
def booking_ticket_summary(ticket: str) -> dict:
    """#56 (audit follow-up, 15-Dec-2026): read-only ticket details for the Desk 'FX Technician
    Booking' form, shown once a ticket is picked there. Reads live off the ticket (via
    resolve_ticket_vehicle/resolve_ticket_party) rather than storing a copy on the booking, so it
    can't go stale the way the fields F4 removed did."""
    doc = frappe.get_doc("HD Ticket", ticket)
    doc.check_permission("read")
    party = resolve_ticket_party(ticket)
    return {
        "ticket": doc.name,
        "type": doc.ticket_type,
        "stage": doc.fx_stage,
        "subject": doc.subject,
        "raised_by": doc.raised_by,
        "chassis": resolve_ticket_vehicle(ticket),
        "customer": frappe.db.get_value("Customer", party, "customer_name") if party else None,
    }


def _expense_approved(doc, old) -> bool:
    """Only asked when leaving Job Expense: is this ticket's latest Job Expense approved?"""
    if old != Status.JOB_EXPENSE or not doc.name:
        return True
    from sas_forcex_fleeto.forcex_fleeto.doctype.fx_job_expense.fx_job_expense import is_approved
    return is_approved(doc.name)


def _log_stage(doc, old):
    """Every stage change: a Stage History row now, and an activity-feed note after the save."""
    if doc.fx_stage == old:
        return
    who = get_fullname(frappe.session.user)
    entry = expenses.stage_log_entry(old, doc.fx_stage, who, now_datetime())
    doc.append("fx_stage_log", {"from_stage": entry["from_stage"], "to_stage": entry["to_stage"],
                                "changed_by": frappe.session.user, "changed_on": entry["changed_on"]})
    doc.flags.fx_stage_note = entry["note"]


def after_save_hd_ticket(doc, method=None):
    """Put the stage change in the ticket's Comments, where agents already look.

    Helpdesk 16 reads ticket comments from core Comment (HD Ticket Comment was
    migrated away), so the note is added there, stamped with the current user.
    """
    note = doc.flags.pop("fx_stage_note", None)
    if note:
        doc.add_comment("Comment", text=f"<p>{escape_html(note)}</p>")

    if doc.has_value_changed("subject"):
        _resync_booking_titles_for_ticket(doc.name, doc.subject)


def _resync_booking_titles_for_ticket(ticket_name: str, subject: str) -> None:
    """Found during audit (18-Dec-2026): booking_title and ticket_subject on FX Technician
    Booking are only set when the booking itself is saved, so an existing booking went stale
    whenever an agent edited the ticket's subject afterwards. Keep them in step instead.
    """
    new_title = f"{ticket_name}, {subject}" if subject else ticket_name
    for name in frappe.get_all("FX Technician Booking", filters={"ticket": ticket_name}, pluck="name"):
        frappe.db.set_value(
            "FX Technician Booking", name,
            {"ticket_subject": subject or "", "booking_title": new_title},
            update_modified=False,
        )


def _in_warranty(doc) -> bool:
    """At least one part may go to inspection (in warranty, or goodwill approved)."""
    return any(p.warranty_status == "Active" or p.state == PartState.TO_INSPECT for p in doc.get("fx_parts") or [])


def _may_approve_goodwill() -> bool:
    return GOODWILL_APPROVER_ROLE in frappe.get_roles()


def _summary(parts) -> str:
    return claim_parts.summary([(p.component_type or "Part", p.serial_no, p.warranty_status, p.state) for p in parts])


def _registry_row(vehicle, serial):
    """The Konnect component row for this vehicle and serial, if there is one."""
    if not (vehicle and serial):
        return None
    return frappe.db.get_value(
        "FX Vehicle Component", {"parent": vehicle, "parenttype": "FX Vehicle Registry", "serial_no": serial},
        ["component_type", "warranty_start", "warranty_end"], as_dict=True)


def _match_and_warranty(doc, part):
    """Part discrepancy & override (SOW §1) + warranty status, for one claimed part,
    evaluated on the ticket's creation day."""
    if not part.get("serial_no"):
        return
    row = _registry_row(doc.get("fx_vehicle"), part.serial_no)
    if not row and doc.fx_stage != Status.DRAFT and not part.get("override_reason"):
        frappe.throw(_("Serial {0} is not on this vehicle in Konnect. Enter a Part Override Reason on that part.")
                     .format(part.serial_no))
    if row:
        part.component_type = row.component_type
    if not part.get("component_type"):
        return
    on = getdate(doc.creation) if doc.get("creation") else getdate(nowdate())
    model = frappe.db.get_value("FX Vehicle Registry", doc.fx_vehicle, "model") if doc.get("fx_vehicle") else None
    policy = warranty_policy(part.component_type, model)
    km = {"km_limit": policy.km_limit if policy else None, "odometer_km": doc.get("fx_odometer_km")}
    if row and row.warranty_end:
        result = warranty_rules.status_for_end(getdate(row.warranty_end), on, **km)
    else:  # override case: fall back to the vehicle's sale date
        sale = frappe.db.get_value("FX Vehicle Registry", doc.fx_vehicle, "invoice_date") if doc.get("fx_vehicle") else None
        result = warranty_rules.evaluate(getdate(sale) if sale else None, policy.months if policy else 0, on=on, **km)
    part.warranty_status = result.status
    part.warranty_expires_on = result.expires_on


def _evidence_gate(doc, t, old):
    """Screen 1: a warranty claim cannot leave Draft without its parts, the invoice and a photo."""
    if t != TicketType.WARRANTY or old not in (None, Status.DRAFT) or doc.fx_stage == Status.DRAFT:
        return
    missing = warranty_rules.missing_evidence(doc.get("fx_claim_for") or ClaimFor.CUSTOMER,
                                              {key: doc.get(f) for f, key in EVIDENCE.items()})
    labels = {key: doc.meta.get_label(f) for f, key in EVIDENCE.items()}
    readable = [" or ".join(labels.get(x, x) for x in m.split(" or ")) for m in missing]
    if not doc.get("fx_parts"):
        readable.insert(0, _("at least one Claimed Part"))
    if readable:
        frappe.throw(_("Attach before submitting: {0}").format(", ".join(readable)), title=_("Evidence missing"))


# ==========================================================================
# Parts: one place that changes a part and keeps the ticket's stage in step
# ==========================================================================
def part_on_ticket(ticket: str, serial: str):
    """The claimed part with this serial on this ticket (refuses if there is none)."""
    part = frappe.db.get_value(PART_DOCTYPE, {"parent": ticket, "parenttype": "HD Ticket", "serial_no": serial},
                               ["name", "serial_no", "component_type", "state", "warranty_status"], as_dict=True)
    if not part:
        frappe.throw(_("Serial {0} is not a claimed part on ticket {1}").format(serial, ticket))
    return part


def update_part(ticket: str, serial: str, **values) -> str:
    """Write a part's system fields, then move the ticket to where its parts now lead."""
    frappe.db.set_value(PART_DOCTYPE, part_on_ticket(ticket, serial).name, values)
    return sync_stage(ticket)


def sync_stage(ticket: str) -> str:
    """Bring a warranty claim's stage in line with its parts (services/claim_parts.ticket_stage).
    Only stages that documents drive are synced; button stages (dispatch, closing) stay put."""
    doc = frappe.get_doc("HD Ticket", ticket)
    parts = doc.get("fx_parts") or []
    if lane(doc) != TicketType.WARRANTY or not parts or doc.fx_stage not in ticket_flow.DOCUMENT_DRIVEN:
        doc.db_set("fx_parts_summary", _summary(parts), update_modified=False)
        return doc.fx_stage
    stage = claim_parts.ticket_stage([p.state for p in parts])
    if stage != doc.fx_stage:
        move_ticket(ticket, stage)
    else:
        doc.db_set("fx_parts_summary", _summary(parts), update_modified=False)
    return stage


# ==========================================================================
# Agent actions (Helpdesk header buttons + Desk buttons)
# ==========================================================================
def next_stages_for(doc) -> list[str]:
    """Stages the current user may move this ticket to now; these become the buttons.

    Same rules as validate_hd_ticket, so a button is never offered that the save
    would then refuse. Document-driven stages offer none (ticket_flow.manual_next_statuses).
    """
    t = lane(doc)
    if not t:
        return []
    current = doc.get("fx_stage") or Status.DRAFT
    allowed = []
    for stage in ticket_flow.manual_next_statuses(t, current):
        try:
            ticket_flow.check_warranty_gate(current, stage, in_warranty=_in_warranty(doc),
                                            may_approve_goodwill=_may_approve_goodwill())
            ticket_flow.check_expense_gate(current, stage, expense_approved=_expense_approved(doc, current))
        except ticket_flow.InvalidTransition:
            continue
        allowed.append(stage)
    return allowed


@frappe.whitelist()
def next_stages(ticket: str) -> list[str]:
    doc = frappe.get_doc("HD Ticket", ticket)
    doc.check_permission("read")
    return next_stages_for(doc)


@frappe.whitelist()
def set_stage(ticket: str, stage: str) -> str:
    """Move a ticket one step. Every rule runs in validate_hd_ticket on save."""
    if stage == Status.MATERIAL_RECEIVED:
        # Receiving the parts is also the warranty decision; never leave a claim parked here.
        return receive_material(ticket)
    doc = frappe.get_doc("HD Ticket", ticket)
    doc.check_permission("write")
    doc.fx_stage = stage
    doc.save()
    return doc.fx_stage


@frappe.whitelist()
def receive_material(ticket: str) -> str:
    """Warranty lane, first diamond: the parts are in hand, so each part is decided on its own:
    in warranty -> inspect, expired with goodwill asked -> goodwill, otherwise rejected."""
    doc = frappe.get_doc("HD Ticket", ticket)
    doc.check_permission("write")
    if lane(doc) != TicketType.WARRANTY:
        frappe.throw(_("Only warranty claims receive material"))
    if not doc.get("fx_parts"):
        frappe.throw(_("Add the faulty parts to Claimed Parts first"))
    doc.fx_stage = Status.MATERIAL_RECEIVED
    doc.save()
    for part in doc.fx_parts:
        if part.state == PartState.NEW:
            frappe.db.set_value(PART_DOCTYPE, part.name, "state", claim_parts.on_receipt(
                in_warranty=part.warranty_status == "Active", wants_goodwill=bool(part.goodwill_requested)))
    return sync_stage(ticket)


@frappe.whitelist()
def decide_goodwill(ticket: str, part: str, approve: int | str) -> str:
    """The Operations Head approves or refuses goodwill for ONE expired part."""
    if not _may_approve_goodwill():
        frappe.throw(_("Only {0} can decide goodwill").format(GOODWILL_APPROVER_ROLE), frappe.PermissionError)
    doc = frappe.get_doc("HD Ticket", ticket)
    doc.check_permission("write")
    row = next((p for p in doc.get("fx_parts") or [] if p.name == part), None)
    if not row:
        frappe.throw(_("That part is not on this ticket"))
    with business_rules("Goodwill decision not allowed"):
        state = claim_parts.on_goodwill(row.state, approve=bool(cint(approve)))
    frappe.db.set_value(PART_DOCTYPE, row.name, {"state": state, "goodwill_decided_by": frappe.session.user})
    return sync_stage(ticket)


# ==========================================================================
# Parts & evidence panel in Helpdesk (public/js/fleeto_helpdesk.js)
# ==========================================================================
def is_evidence_field(fieldname: str) -> bool:
    """Only the evidence attachments may be set from the panel."""
    return fieldname in EVIDENCE


def can_remove_part(state: str | None) -> bool:
    """A part can be taken off the claim until it has been received."""
    return state in (None, "", PartState.NEW)


DOCSTATUS_LABELS = {0: "Draft", 1: "Submitted", 2: "Cancelled"}


def linked_state(row: dict) -> str:
    """What the panel shows next to a linked document: its approval step, else its own status.

    Bookings are never submitted, so falling back to docstatus alone would call every booking "Draft".
    """
    return row.get("workflow_state") or row.get("status") or DOCSTATUS_LABELS.get(row.get("docstatus"), "Draft")


@frappe.whitelist()
def get_steps(ticket: str) -> list[dict]:
    """The stepper across the top of a Helpdesk ticket: each step, with who moved it there and when."""
    doc = frappe.get_doc("HD Ticket", ticket)
    doc.check_permission("read")
    moves = [stepper.Move(r.to_stage, get_fullname(r.changed_by) if r.changed_by else "", r.changed_on)
             for r in doc.get("fx_stage_log") or []]
    created = stepper.Move(stepper.CREATED, get_fullname(doc.owner), get_datetime(doc.creation))
    # The ticket's bookings stand in for visits its log missed (tickets moved before the log was kept).
    visits = stepper.visits_from_bookings(
        frappe.get_all("FX Technician Booking", filters={"ticket": ticket}, pluck="status"))
    return [{"stage": st.stage, "label": st.label, "state": st.state, "by": st.by,
             "at": when.stamp(st.at)}
            for st in stepper.steps(doc.ticket_type, doc.fx_stage, moves, created=created, visits_on_record=visits)]


def activity_times(emails: list[tuple], comments: list[tuple]) -> dict[str, str]:
    """{activity item id: "Thu, Nov 5, 2026 4:32 PM"}. Helpdesk gives each activity item the id
    "email:<Communication>" or "comment:<Comment>"; the page script matches on those."""
    out = {}
    for prefix, rows in (("email", emails), ("comment", comments)):
        for name, at in rows:
            if at:
                out[f"{prefix}:{name}"] = when.stamp(at)
    return out


@frappe.whitelist()
def get_activity_times(ticket: str) -> dict[str, str]:
    """Exact time of every email and comment on a ticket, for the activity feed."""
    doc = frappe.get_doc("HD Ticket", ticket)
    doc.check_permission("read")
    ref = {"reference_doctype": "HD Ticket", "reference_name": ticket}
    emails = frappe.get_all("Communication", filters=ref, fields=["name", "communication_date"], as_list=True)
    comments = frappe.get_all("Comment", filters=ref, fields=["name", "creation"], as_list=True)
    return activity_times(emails, comments)


def vehicle_parts_to_offer(components: list[dict], claimed: set[str]) -> list[dict]:
    """The vehicle's serialised parts not yet on the claim, so the agent picks instead of typing."""
    taken = {s.strip().upper() for s in claimed}
    return [{"serial_no": c["serial_no"].strip(), "component_type": c.get("component_type") or ""}
            for c in components
            if (c.get("serial_no") or "").strip() and c["serial_no"].strip().upper() not in taken]


def needs_inspection(state: str, inspection: str | None) -> bool:
    """A part waiting at the inspection bench with no Material Inspection started yet."""
    return state == "To Inspect" and not inspection


def inspect_action(state: str, inspection: str | None, serial_no: str, drafts: dict[str, str]) -> tuple:
    """The panel's inspection button for a part: ("new", None), ("continue", draft) or (None, None).
    `drafts` maps serial number to an inspection already started (draft) on this ticket."""
    if not needs_inspection(state, inspection):
        return None, None
    draft = drafts.get(serial_no)
    return ("continue", draft) if draft else ("new", None)


def _vehicle_parts(doc) -> list[dict]:
    """Parts of the ticket's vehicle (Konnect data), found by its chassis number."""
    chassis = (doc.get("fx_chassis_no") or "").strip().upper()
    if not chassis or not frappe.db.exists("FX Vehicle Registry", chassis) \
            or not frappe.has_permission("FX Vehicle Registry", "read", doc=chassis):
        return []
    comps = frappe.get_all("FX Vehicle Component", filters={"parent": chassis, "parenttype": "FX Vehicle Registry"},
                           fields=["serial_no", "component_type"], order_by="idx")
    return vehicle_parts_to_offer(comps, {p.serial_no or "" for p in doc.get("fx_parts") or []})


@frappe.whitelist()
def get_claim(ticket: str) -> dict:
    """Everything the panel shows: parts, evidence files, and the documents linked to the ticket."""
    doc = frappe.get_doc("HD Ticket", ticket)
    doc.check_permission("read")
    linked = {}
    for dt, label in (("FX Technician Booking", "Bookings"), ("FX Job Card", "Job Cards"),
                      ("FX Job Expense", "Job Expenses"), ("FX Material Inspection", "Inspections"),
                      ("FX Supplier RMA", "Supplier RMA")):
        if frappe.db.exists("DocType", dt) and frappe.has_permission(dt, "read"):
            extra = {"FX Job Expense": ["workflow_state"], "FX Technician Booking": ["status"]}.get(dt, [])
            rows = frappe.get_all(dt, filters={"ticket": ticket}, fields=["name", "docstatus", "modified", *extra],
                                  order_by="creation asc")
            for r in rows:
                r["state"] = linked_state(r)
            linked[label] = {"doctype": dt, "rows": rows}
    # Inspections started but not submitted: the panel continues them instead of starting a second one.
    drafts = {r.serial_no: r.name for r in frappe.get_all(
        "FX Material Inspection", filters={"ticket": ticket, "docstatus": 0}, fields=["name", "serial_no"])}
    return {
        "ticket": ticket, "type": doc.ticket_type, "stage": doc.fx_stage, "claim_for": doc.get("fx_claim_for"),
        "parts": [{"name": p.name, "serial_no": p.serial_no, "component_type": p.component_type, "issue": p.issue,
                   "state": p.state, "warranty_status": p.warranty_status, "goodwill_requested": p.goodwill_requested,
                   "removable": can_remove_part(p.state),
                   "inspect": inspect_action(p.state, p.get("inspection"), p.serial_no, drafts)}
                  for p in doc.get("fx_parts") or []],
        "vehicle_parts": _vehicle_parts(doc),
        "evidence": [{"field": f, "label": doc.meta.get_label(f), "file": doc.get(f)} for f in EVIDENCE],
        "may_decide_goodwill": _may_approve_goodwill(),
        "may_inspect": bool(frappe.has_permission("FX Material Inspection", "create")),
        "linked": linked,
    }


@frappe.whitelist()
def add_part(ticket: str, serial_no: str, issue: str = "", goodwill_requested: int | str = 0,
             override_reason: str = "") -> dict:
    doc = frappe.get_doc("HD Ticket", ticket)
    doc.check_permission("write")
    doc.append("fx_parts", {"serial_no": (serial_no or "").strip(), "issue": issue,
                            "goodwill_requested": cint(goodwill_requested), "override_reason": override_reason})
    doc.save()
    return get_claim(ticket)


@frappe.whitelist()
def remove_part(ticket: str, part: str) -> dict:
    doc = frappe.get_doc("HD Ticket", ticket)
    doc.check_permission("write")
    row = next((p for p in doc.get("fx_parts") or [] if p.name == part), None)
    if not row:
        frappe.throw(_("That part is not on this ticket"))
    if not can_remove_part(row.state):
        frappe.throw(_("Part {0} is already {1}; it cannot be removed.").format(row.serial_no, row.state))
    doc.remove(row)
    doc.save()
    return get_claim(ticket)


@frappe.whitelist()
def set_evidence(ticket: str, field: str, file_url: str = "") -> dict:
    if not is_evidence_field(field):
        frappe.throw(_("{0} is not an evidence field").format(field), frappe.PermissionError)
    doc = frappe.get_doc("HD Ticket", ticket)
    doc.check_permission("write")
    doc.set(field, file_url or None)
    doc.save()
    return get_claim(ticket)


# ==========================================================================
# install / migrate
# ==========================================================================
def setup():
    """Idempotent: custom fields, ticket types, template fields, form script. Runs on every migrate."""
    if "helpdesk" not in frappe.get_installed_apps():
        return
    from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

    create_custom_fields(CUSTOM_FIELDS, update=True)
    for t in TICKET_TYPES:
        if not frappe.db.exists("HD Ticket Type", t):
            frappe.get_doc({"doctype": "HD Ticket Type", "name": t, "description": f"FLEETO {t.lower()} ticket"}).insert(
                ignore_permissions=True)
    try:  # Helpdesk reads ticket.template or helpdesk.consts.DEFAULT_TICKET_TEMPLATE
        from helpdesk.consts import DEFAULT_TICKET_TEMPLATE as tpl_name
    except ImportError:
        tpl_name = "Default"
    if frappe.db.exists("HD Ticket Template", tpl_name):
        tpl = frappe.get_doc("HD Ticket Template", tpl_name)
        rows = ordered_template_rows([f.as_dict() for f in tpl.fields])  # read before clearing
        tpl.set("fields", [])
        for row in rows:
            tpl.append("fields", row)
        tpl.save(ignore_permissions=True)
    ensure_expense_workflow()
    ensure_ticket_export()
    for rec in form_script_records():
        name = rec.pop("name")
        if frappe.db.exists("HD Form Script", name):
            frappe.get_doc("HD Form Script", name).update(rec).save(ignore_permissions=True)
        else:
            frappe.get_doc({"doctype": "HD Form Script", "__newname": name, "name": name, **rec}).insert(
                ignore_permissions=True)


def ensure_expense_workflow():
    """Frappe Workflow "FX Job Expense Approval" (Annex 2): Service Engineer sends, Service Head
    approves, then CRM approves (which submits it). Built from services/expenses, idempotent."""
    if not frappe.db.exists("DocType", "FX Job Expense"):
        return
    for state in expenses.WORKFLOW_STATES:
        if not frappe.db.exists("Workflow State", state["state"]):
            frappe.get_doc({"doctype": "Workflow State", "workflow_state_name": state["state"]}).insert(
                ignore_permissions=True)
    for action in {t["action"] for t in expenses.WORKFLOW_TRANSITIONS}:
        if not frappe.db.exists("Workflow Action Master", action):
            frappe.get_doc({"doctype": "Workflow Action Master", "workflow_action_name": action}).insert(
                ignore_permissions=True)
    name = expenses.WORKFLOW_NAME
    wf = frappe.get_doc("Workflow", name) if frappe.db.exists("Workflow", name) else frappe.new_doc("Workflow")
    wf.update({"workflow_name": name, "document_type": "FX Job Expense", "is_active": 1,
               "workflow_state_field": "workflow_state", "send_email_alert": 0})
    wf.set("states", [dict(s) for s in expenses.WORKFLOW_STATES])
    wf.set("transitions", [dict(t) for t in expenses.WORKFLOW_TRANSITIONS])
    wf.save(ignore_permissions=True)


# Roles that may download the ticket list (Helpdesk's Export button). Native permission, per role.
EXPORT_ROLES = ("Agent", "FX CRM", "FX Coordinator", "FX Technical Coordinator", "FX Operations Head",
                "FX Warranty Service Head")


def ensure_ticket_export():
    """Give the 'export' right on HD Ticket to the agent roles (Custom DocPerm, idempotent)."""
    from frappe.permissions import add_permission, update_permission_property

    for role in EXPORT_ROLES:
        if not frappe.db.exists("Role", role):
            continue
        if not frappe.db.exists("Custom DocPerm", {"parent": "HD Ticket", "role": role, "permlevel": 0}):
            add_permission("HD Ticket", role, 0)
        update_permission_property("HD Ticket", role, 0, "export", 1, validate=False)
        update_permission_property("HD Ticket", role, 0, "report", 1, validate=False)
