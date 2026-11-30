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
    after_migrate                        -> setup  (fields, types, template, form script)
    doctype_js["HD Ticket"]              -> public/js/hd_ticket_fx.js
"""

from __future__ import annotations

import frappe
from frappe import _
from frappe.utils import cint, getdate, nowdate

from sas_forcex_fleeto.forcex_fleeto.services import claim_parts, ticket_flow, warranty_rules
from sas_forcex_fleeto.forcex_fleeto.services.constants import (
    ClaimFor,
    PartState,
    Status,
    TicketType,
)
from sas_forcex_fleeto.forcex_fleeto.utils import business_rules, move_ticket, warranty_policy

LANES = {TicketType.SERVICE.value, TicketType.WARRANTY.value}
PART_DOCTYPE = "FX Claimed Part"

# ASSUMPTION (decision D3): the MD's goodwill approval is recorded by the Operations Head.
GOODWILL_APPROVER_ROLE = "FX Operations Head"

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


CUSTOM_FIELDS = {"HD Ticket": [
    # Its own tab on the Desk form, right after Details (before Helpdesk's SLA tab): without
    # it the FLEETO sections landed inside the SLA tab. "Edit parts & evidence" opens it.
    _f("fx_tab", "Tab Break", "FLEETO", "key"),
    _f("fx_section", "Section Break", "FLEETO Service & Warranty", "fx_tab"),
    _f("fx_stage", "Select", "Stage", "fx_section", options="\n".join(Status.values()), default=Status.DRAFT,
       in_standard_filter=1, in_list_view=1, read_only=1, depends_on=NOT_ON_NEW_TICKET),
    _f("fx_claim_for", "Select", "Claim For", "fx_stage", options="\n".join(["", *ClaimFor.values()])),
    _f("fx_business_partner", "Link", "Dealer / Distributor", "fx_claim_for", options="Customer"),
    _f("fx_col1", "Column Break", "", "fx_business_partner"),
    _f("fx_vehicle", "Link", "Vehicle", "fx_col1", options="FX Vehicle Registry"),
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
    _f("fx_demo_key", "Data", "Demo key", "fx_advance_warranty_claim_invoice", hidden=1, read_only=1),
]}

# The one-part fields these parts rows replaced; patches/move_parts_to_table.py moves
# their data into a row and then removes them.
RETIRED_FIELDS = ("fx_component_type", "fx_component_serial", "fx_warranty_status", "fx_warranty_expires_on",
                  "fx_override_reason", "fx_goodwill_requested", "fx_goodwill_approved_by",
                  "fx_inspection", "fx_supplier_rma", "fx_settle_col", "fx_credit_note")

# HD Ticket Template "Default", in this order: Helpdesk's New Ticket form and the ticket's
# details panel both show these. Ticket Type, Customer and Priority are Helpdesk's own fields:
# on the template they also appear on New Ticket (Helpdesk adds them to the panel only).
TEMPLATE_FIELDS = ["ticket_type", "customer", "priority", "fx_claim_for", "fx_business_partner", "fx_vehicle",
                   "fx_odometer_km", "fx_stage", "fx_call_channel", "fx_triage_outcome", "fx_parts_summary",
                   "fx_customer_invoice", "fx_component_photo"]
TEMPLATE_REQUIRED = {"ticket_type", "customer"}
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
#   "Edit parts" opens the Desk form: the Helpdesk ticket panel only shows simple fields.
FORM_SCRIPT = """
async function setupForm({ doc, call, toast }) {
  // New Ticket page (no name yet): a way to register a vehicle that is not in the list.
  const newVehicle = { label: "+ New vehicle", onClick: () => window.open("/desk/fx-vehicle-registry/new", "_blank") };
  if (doc && !doc.name) return { actions: [newVehicle] };
  if (!doc || !["Service", "Warranty"].includes(doc.ticket_type)) return { actions: [] };
  const api = "sas_forcex_fleeto.forcex_fleeto.integrations.helpdesk.";
  const next = await call(api + "next_stages", { ticket: doc.name });
  const run = (method, args, ok) =>
    call(api + method, args)
      .then(() => { toast.success(ok); window.location.reload(); })
      .catch((e) => toast.error((e && (e.messages && e.messages[0])) || (e && e.message) || "Not allowed"));
  const actions = (next || []).map((stage) => ({
    label: "→ " + stage,
    onClick: () => stage === "Material Received"
      ? run("receive_material", { ticket: doc.name }, "Material received")
      : run("set_stage", { ticket: doc.name, stage }, "Moved to " + stage),
  }));
  actions.push({ label: "Edit parts & evidence", onClick: () => window.open("/desk/hd-ticket/" + encodeURIComponent(doc.name) + "#fx_tab", "_blank") });
  return { actions };
}
"""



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
    rows = [r for r in rows if r.get("fieldname") not in RETIRED_FIELDS]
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
    _documents_drive_their_stages(doc, t, old)
    _evidence_gate(doc, t, old)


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
# install / migrate
# ==========================================================================
def setup():
    """Idempotent: custom fields, ticket types, template fields, form script. Runs on every migrate."""
    if "helpdesk" not in frappe.get_installed_apps():
        return
    from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

    create_custom_fields(CUSTOM_FIELDS, update=True)
    for t in sorted(LANES):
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
    for rec in form_script_records():
        name = rec.pop("name")
        if frappe.db.exists("HD Form Script", name):
            frappe.get_doc("HD Form Script", name).update(rec).save(ignore_permissions=True)
        else:
            frappe.get_doc({"doctype": "HD Form Script", "__newname": name, "name": name, **rec}).insert(
                ignore_permissions=True)
