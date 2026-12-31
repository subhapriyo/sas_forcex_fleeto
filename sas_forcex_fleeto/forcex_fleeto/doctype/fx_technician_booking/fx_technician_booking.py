"""
FX Technician Booking ? Screen 3 (Centralised Field Resource Calendar).

Double-booking protection, two layers:
  1. scheduler.find_conflicts()  ? the rule ("what counts as busy").
  2. Row lock on the Employee    ? the guarantee. Two coordinators clicking
     "Confirm" on the same slot at the same second are serialised: the
     second request waits, then sees the first booking and fails cleanly.
     (A plain SELECT check alone has a race window.)
"""

import frappe
from frappe import _
from frappe.desk.search import search_widget
from frappe.model.document import Document
from frappe.model.naming import getseries
from frappe.utils import cint, getdate, now_datetime

from sas_forcex_fleeto.forcex_fleeto.services import scheduler, when
from sas_forcex_fleeto.forcex_fleeto.services.constants import Status, TicketType
from sas_forcex_fleeto.forcex_fleeto.services.ticket_flow import ASSIGNABLE_STAGES, BOOKABLE_STAGES
from sas_forcex_fleeto.forcex_fleeto.utils import as_time, business_rules, move_ticket

# Counter row in the standard Series table, shared with the back-fill patch.
SERIAL_KEY = "FX-TB-SNO-"


class FXTechnicianBooking(Document):
    """A technician's time slot: a service visit (Assigned) or unavailable time (Blocked)."""

    def before_insert(self):
        # The ID stays a hash; this is the readable running number (0001, 0002 ...) shown first in the list.
        self.serial_no = getseries(SERIAL_KEY, 4)

    def validate(self):
        if not self.ticket:
            self.ticket_no = None  # fetch_from fills it from the ticket, but does not clear it
            self.ticket_subject = None
        self._set_booking_title()
        with business_rules("Booking not possible"):
            scheduler.validate_booking(self._as_booking())
            if self._time_is_being_chosen():
                scheduler.check_not_in_past(self._as_booking(), now_datetime())
            if self._is_new_commitment():
                self._assert_ticket_ready_for_visit()
        if self.status in scheduler.BUSY_STATUSES:
            self._prevent_double_booking()

    def on_update(self):
        """A newly assigned booking moves the ticket to Visit Scheduled and queues the WhatsApp alert."""
        before = self.get_doc_before_save()
        newly_assigned = self.status == "Assigned" and (not before or before.status != "Assigned")
        if newly_assigned and self.ticket:
            ticket_status = frappe.db.get_value("HD Ticket", self.ticket, "fx_stage")
            if ticket_status in BOOKABLE_STAGES:
                move_ticket(self.ticket, Status.VISIT_SCHEDULED)
            if self.notify:
                # Do not slow the save down with an HTTP call to the WhatsApp provider.
                frappe.enqueue("sas_forcex_fleeto.forcex_fleeto.adapters.whatsapp.send_booking_alert",
                               booking=self.name, enqueue_after_commit=True)

    # ----------------------------------------------------------------------
    def _set_booking_title(self):
        """Bold line shown when this booking appears in a Link-field dropdown (e.g. FX Job Card's
        Booking field, client ask 18-Dec-2026): the ticket's number and subject, so the person
        picks by what the job is rather than this booking's own hash ID."""
        if self.ticket:
            subject = frappe.db.get_value("HD Ticket", self.ticket, "subject") or ""
            self.booking_title = f"{self.ticket}, {subject}" if subject else self.ticket
        else:
            self.booking_title = self.serial_no or self.name or ""

    def _time_is_being_chosen(self) -> bool:
        """True for a new booking or a moved one; closing an old visit (Done, Cancelled) is left alone.

        Demo and history loaders set flags.fx_allow_past_booking to record visits that already happened.
        """
        if self.flags.fx_allow_past_booking:
            return False
        return self.is_new() or self.has_value_changed("booking_date") or self.has_value_changed("from_time")

    def _is_new_commitment(self) -> bool:
        """True only when this save puts a fresh job on the calendar: a new booking, one whose
        ticket just changed, or one just becoming Assigned (audit P1, 15-Dec-2026).

        Re-saving the time of an already-Assigned booking, or closing an old one (Done,
        Cancelled), is left alone ? the ticket may have moved past Visit Scheduled since, and
        that is fine; only a NEW commitment needs the ticket to still be ready for a visit.
        """
        if self.status != "Assigned" or not self.ticket:
            return False
        before = self.get_doc_before_save()
        return self.is_new() or (before and before.status != "Assigned") or self.has_value_changed("ticket")

    def _assert_ticket_ready_for_visit(self):
        """Only a Service ticket waiting for a visit (or already Visit Scheduled, so a cancelled
        booking can be replaced) may be booked. Checked here, not just left to the picker dropdown
        (fx_technician_board.js bookable_tickets), so a booking made from the Desk form or the API
        is held to the same rule ? otherwise a warranty claim or a closed ticket can get a
        technician slot and a WhatsApp visit alert for a visit the ticket itself doesn't show.
        """
        t = frappe.db.get_value("HD Ticket", self.ticket, ["ticket_type", "fx_stage"], as_dict=True)
        if not t:
            frappe.throw(_("Ticket {0} does not exist").format(self.ticket))
        if t.ticket_type != TicketType.SERVICE or t.fx_stage not in ASSIGNABLE_STAGES:
            frappe.throw(_("{0} is not ready for a technician visit (stage: {1}).").format(self.ticket, t.fx_stage))

    def _as_booking(self) -> scheduler.Booking:
        return scheduler.Booking(
            technician=self.technician, day=getdate(self.booking_date),
            start=as_time(self.from_time), end=as_time(self.to_time),
            ticket=self.ticket or "", status=self.status, name=self.name or "",
        )

    def _prevent_double_booking(self):
        # Layer 2: serialise all bookings for this technician.
        """Lock the technician's row, then refuse any overlap with their other busy bookings that day."""
        frappe.db.get_value("Employee", self.technician, "name", for_update=True)

        rows = frappe.get_all(
            "FX Technician Booking",
            filters={"technician": self.technician, "booking_date": self.booking_date, "name": ["!=", self.name or ""]},
            fields=["ticket", "from_time", "to_time", "status"],
        )
        existing = [
            scheduler.Booking(self.technician, getdate(self.booking_date), as_time(r.from_time), as_time(r.to_time),
                              r.ticket or "", r.status)
            for r in rows
        ]
        clashes = scheduler.find_conflicts(self._as_booking(), existing)
        if clashes:
            c = clashes[0]
            who = frappe.db.get_value("Employee", self.technician, "employee_name") or self.technician
            frappe.throw(
                _("{0} is already booked {1}?{2} ({3}).").format(  # noqa: RUF001 - en dash: a time range, shown to users
                    who, when.clock(c.start), when.clock(c.end), c.ticket or c.status),
                title=_("Calendar conflict"),
            )

@frappe.whitelist()
def booking_query(doctype: str, txt: str, searchfield: str, start, page_len, filters=None) -> list:
    """Booking picker for the `booking` Link field on FX Job Card (client ask, 18-Dec-2026).

    The bold line (Ticket No, Ticket Name) comes from this doctype's title_field
    (`booking_title`) + show_title_field_in_link, same as everywhere else a Booking is picked.
    This query controls the grey line beneath it -- Booking No, Technician Name. The ID is left out
    (client ask, 31-Dec-2026) but can still be typed to search.

    Frappe's own build_for_autosuggest() (frappe/desk/search.py) unconditionally prepends the
    raw record name to that grey line whenever show_title_field_in_link is on for this doctype,
    regardless of what a custom query returns -- a framework-wide limitation, not something this
    query can suppress. Accepted as-is per the client's decision (18-Dec-2026): bold line is
    clean; grey line shows the raw ID first, then Booking No, Technician Name.
    """
    # A custom Link query does not apply the doctype's title_field / show_title_field_in_link
    # itself -- so the bold line (booking_title) is selected here explicitly, as its own column,
    # alongside the description.
    return frappe.db.sql(
        """select tb.name, tb.booking_title,
                  concat_ws(', ', tb.serial_no, tb.technician_name) as description
           from `tabFX Technician Booking` tb
           where tb.name like %(txt)s
              or tb.serial_no like %(txt)s
              or tb.technician like %(txt)s
              or tb.technician_name like %(txt)s
              or tb.booking_title like %(txt)s
           order by tb.modified desc
           limit %(page_len)s offset %(start)s""",
        {"txt": f"%{txt}%", "start": cint(start), "page_len": cint(page_len)},
    )


@frappe.whitelist()
def technician_query(doctype: str, txt: str, searchfield: str, start, page_len, filters=None) -> list:
    """Technician picker (client ask, 31-Dec-2026): the employee's name, then ID and email.

    Who is listed, and in what order, stays with the standard Employee search; this only adds
    the email. The form script turns the "name<newline>email" description into the two lines.
    """
    found = search_widget("Employee", txt, start=cint(start), page_length=cint(page_len), filters=filters)
    people = {
        e.name: e for e in frappe.get_list(
            "Employee", filters={"name": ["in", [row[0] for row in found]]},
            fields=["name", "employee_name", "user_id", "company_email", "personal_email"],
        )
    }
    rows = []
    for row in found:
        person = people.get(row[0]) or frappe._dict()
        email = person.user_id or person.company_email or person.personal_email
        rows.append((row[0], "\n".join(filter(None, (person.employee_name, email)))))
    return rows


@frappe.whitelist()
def ticket_query(doctype: str, txt: str, searchfield: str, start, page_len, filters=None) -> list:
    """Ticket picker for the `ticket` Link field on this form (client ask, 17-Dec-2026).

    By default hides Closed tickets and tickets that already have a (non-cancelled) booking
    against them. The Desk form's two checkboxes, `show_closed_tickets` and
    `show_already_booked_tickets`, each reveal their own hidden group independently.
    `booking_name` (the booking being edited, blank for a new one) is excluded from the
    "already booked" check, so a booking's own ticket is never hidden by itself.

    Grey line shows the ticket number and its status (client ask, 18-Dec-2026): HD Ticket's
    title_field is subject, so the 3-column result here (name, subject, status) is handled the
    same way as FX Technician Booking's own booking_query -- the bold line comes from subject,
    and the grey line is built from whatever follows it (the ticket number, then status).
    """
    filters = filters or {}
    conditions = ["(name like %(txt)s or subject like %(txt)s)"]
    values = {"txt": f"%{txt}%", "start": cint(start), "page_len": cint(page_len),
              "booking_name": filters.get("booking_name") or ""}

    if not cint(filters.get("show_closed_tickets")):
        conditions.append("status != 'Closed'")

    if not cint(filters.get("show_already_booked_tickets")):
        conditions.append("""name not in (
            select ticket from `tabFX Technician Booking`
            where ticket is not null and ticket != '' and status != 'Cancelled'
            and name != %(booking_name)s
        )""")

    return frappe.db.sql(
        f"""select name, subject, status from `tabHD Ticket`
            where {' and '.join(conditions)}
            order by modified desc
            limit %(page_len)s offset %(start)s""",
        values,
    )

