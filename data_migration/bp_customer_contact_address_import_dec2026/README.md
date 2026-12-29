# FLEETO Business-Partner Import (C&F / Distributor / Dealer) — Dec 2026

Scripts and data used to import the FLEETO client's business-partner
master data (C&F, Distributor, Dealer Customers, plus their Contacts
and Addresses) into both `fleeto.localhost` and the hosted dev server
`fleeto-dev.sasforcexerp.com`.

## Data files

- `1_CnF_import.xlsx`, `2_Distributor_import.xlsx`, `3_Dealer_import.xlsx` —
  Customer Data Import sheets (9 real Frappe fields only), trimmed from
  the client's original 3-sheet deliverable. Dealer names Title-Cased,
  29 Dealer rows had invalid GSTIN checksums (client typos) and were
  blanked per instruction.
- `BP_Contact_Address_Import.xlsx` — Contact Import / Address Import
  tabs for the same 144 business partners (2 Customers — the 11
  placeholder Distributors, plus Apex Enterprise / M/S Haque
  Enterprise / S M Motors — have no Contact/Address in the source
  data; flagged to the client separately).
- `customer_import_data_final.json`, `contact_address_data_final.json` —
  flattened JSON extracted from the Excel files above, consumed
  directly by the insert scripts (avoids re-parsing Excel on each run).

## Import order (always)

1. Customer: C&F → Distributor → Dealer (`fx_distributor` / `fx_cnf`
   link fields depend on parent records existing first)
2. Contact
3. Address
4. **`rename_contact_docnames.py`** — required every time, see below
5. `verify_import.py`

## Known gotcha: Contact docname duplication

Frappe's `Contact.autoname()` unconditionally recomputes the docname
as `"<first_name>-<first_name>"` at insert time — it ignores an
explicit `name` passed into `frappe.get_doc({...})`. This happened on
both localhost and the hosted dev server despite setting `name`
explicitly in the insert scripts. `rename_contact_docnames.py` must
always be run right after the Contact/Address insert to rename every
Contact back to the single, non-duplicated name (matching the `ID`
column in the Contact Import tab). It reads the desired name from the
Customer→Contact `Dynamic Link` and the JSON's `link_name → id` map,
so it's idempotent — safe to re-run.

## Other notes

- `Green Wheels` appears twice in the Dealer sheet (two different
  Konnect Party Codes). Frappe auto-suffixes the docname of the
  second as `Green Wheels - 1` on insert — expected, not an error.
- 2 Contact rows in the Excel are continuation rows (a second phone
  number for the row above), not separate contacts — 146 Excel rows →
  144 actual Contacts.
- Hosted dev server had 1 pre-existing `Individual`-group Customer
  and a handful of pre-existing unlinked Contacts unrelated to this
  import; left untouched.
