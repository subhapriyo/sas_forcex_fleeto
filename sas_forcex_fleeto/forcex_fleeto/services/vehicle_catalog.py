"""
Vehicle catalogue rules for Annex 1 / 1A (review 3-Dec-2026, decided 9-Dec-2026). Pure: no frappe.

    parse_product()  volt, Ah, chemistry and colour code out of a Konnect product name
    merge_bom()      the model's BOM lines onto a vehicle's component list, without duplicates
    aadhaar_last4()  keep only the last 4 digits of an Aadhaar number
    full_address()   one comma separated line out of the parts of a postal address
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .constants import ComponentType

# Konnect's own two-letter battery codes, mapped to FX Vehicle Product's battery_chemistry Select
# values (Annex 3 SKU import, 25-Dec-2026). This is a different vocabulary from ComponentType's
# Lead-Acid Battery / Lithium-Ion Battery (those classify claimed/warranty parts, not products),
# so these are plain literals, not ComponentType members.
CHEMISTRY_WORDS = {"LED": "Lead Acid", "LI": "Lithium Ferro Phosphate"}


@dataclass(frozen=True)
class ProductInfo:
    volt: int | None
    ah: int | None
    chemistry: str | None
    colour: str | None


def parse_product(name: str | None) -> ProductInfo:
    """'Magnum LED 60V-32AH-1210-MBK' -> 60 V, 32 Ah, lead-acid, colour code MBK.

    Shorter names ('Aayan LI 60V') give what they have; anything unrecognised is left as None.
    """
    text = " ".join((name or "").upper().split())
    volt = re.search(r"(\d+)\s*V\b", text)
    ah = re.search(r"(\d+)\s*AH\b", text)
    chemistry = next((ctype for word, ctype in CHEMISTRY_WORDS.items() if re.search(rf"\b{word}\b", text)), None)
    # The colour code is the last dash-separated part when it is letters only (…-1210-MBK).
    tail = text.rsplit("-", 1)[-1] if "-" in text else ""
    colour = tail if re.fullmatch(r"[A-Z]{2,4}", tail) else None
    return ProductInfo(int(volt.group(1)) if volt else None, int(ah.group(1)) if ah else None, chemistry, colour)


# Columns a BOM line brings to the vehicle's component row (Annex 1A).
BOM_FIELDS = ("description", "make", "qty", "warranty_months")


# A model's BOM is authored once per model (Annex 3 BOM sheet), with its battery/charger
# lines written as lithium (the sheet itself is chemistry-neutral: "Charger", "Battery1"..).
# A single model is sold in several chemistries (Annex 3 SKU sheet), so the BOM's lithium
# lines must be retyped to match each vehicle's own chemistry before merge_bom checks fit -
# otherwise every lead-acid vehicle of a lithium-authored model is refused for carrying a
# lead-acid battery and a lead charger (found 26-Dec-2026, blocked every lead-acid Konnect
# import across all 16 models). NMC is a lithium-ion chemistry too and has no ComponentType
# of its own, so it is left on the lithium types. WTBT (chemistry unknown/unmapped) is left
# unresolved deliberately - see the separate "WTBT charger type" defect note.
# battery_chemistry on FX Vehicle Registry is written in two different vocabularies
# depending on how the vehicle was created: a Konnect import (konnect._upsert) writes the
# parser's ComponentType strings ("Lead-Acid Battery", "Lithium-Ion Battery"); a vehicle
# whose chemistry is filled from FX Vehicle Product (_fill_from_product) gets that
# DocType's own Select wording ("Lead Acid", "Lithium Ferro Phosphate", "Nickel Manganese
# Cobalt"). Both vocabularies are mapped here so resolution works regardless of path.
CHEMISTRY_TO_COMPONENT = {
    "Lead Acid": (ComponentType.LEAD_ACID_BATTERY, ComponentType.LEAD_CHARGER),
    ComponentType.LEAD_ACID_BATTERY: (ComponentType.LEAD_ACID_BATTERY, ComponentType.LEAD_CHARGER),
    "Lithium Ferro Phosphate": (ComponentType.LITHIUM_BATTERY, ComponentType.LITHIUM_CHARGER),
    "Nickel Manganese Cobalt": (ComponentType.LITHIUM_BATTERY, ComponentType.LITHIUM_CHARGER),
    ComponentType.LITHIUM_BATTERY: (ComponentType.LITHIUM_BATTERY, ComponentType.LITHIUM_CHARGER),
}


# FX Model BOM Item's component_type Select also offers these BOM-sheet generic names
# (Annex 3, 25-Dec-2026) as an alternative to the lithium-coded values above - a model's
# BOM may be authored with either vocabulary, so both must resolve the same way (audit F2).
GENERIC_BATTERY_TYPES = {
    ComponentType.BATTERY_1, ComponentType.BATTERY_2, ComponentType.BATTERY_3,
    ComponentType.BATTERY_4, ComponentType.BATTERY_5, ComponentType.BATTERY_6,
}
GENERIC_CHARGER_TYPES = {ComponentType.CHARGER}


def resolve_bom_chemistry(bom: list[dict], chemistry: str | None) -> list[dict]:
    """The model's BOM lines, with its lithium-coded or BOM-sheet-generic battery/charger
    types swapped for the ones that match `chemistry`. Lines of any other component type,
    and the whole BOM when `chemistry` is blank or not in CHEMISTRY_TO_COMPONENT (e.g.
    WTBT), pass through unchanged."""
    mapping = CHEMISTRY_TO_COMPONENT.get(chemistry or "")
    if not mapping:
        return list(bom)
    battery_type, charger_type = mapping
    out = []
    for line in bom:
        ctype = line.get("component_type")
        if ctype == ComponentType.LITHIUM_BATTERY or ctype in GENERIC_BATTERY_TYPES:
            out.append({**line, "component_type": battery_type})
        elif ctype == ComponentType.LITHIUM_CHARGER or ctype in GENERIC_CHARGER_TYPES:
            out.append({**line, "component_type": charger_type})
        else:
            out.append(line)
    return out


def merge_bom(components: list[dict], bom: list[dict]) -> list[dict]:
    """The vehicle's components with every BOM line present exactly once, and no part left behind
    by a model change (audit F1, 15-Dec-2026).

    A BOM line is matched to an existing row of the same component type: first one with the same
    description, else one with no description yet (a row Konnect created from a serial number).
    A matched row only gains the BOM values it is missing, so anything typed on the vehicle stays.
    Unmatched lines are added without a serial number, to be filled in later. Idempotent.

    A row left over once every BOM line has a match is stale only if its component type is not in
    the BOM at all (the vehicle's model changed to a different chemistry, say): drop it when it has
    no serial number (Konnect never actually fitted it), or refuse the save when it does, so a
    person decides rather than losing a fitted part's warranty history silently. A row whose type
    the BOM still lists, just with fewer lines than the vehicle has rows of that type, is left as
    is - it is a vehicle-specific extra, not a leftover.
    """
    out = [dict(c) for c in components]
    if not bom:
        return out  # model's BOM not set up yet, so no part can be judged stale
    used: set[int] = set()

    def find(line, same_description: bool):
        for i, r in enumerate(out):
            if i in used or r.get("component_type") != line.get("component_type"):
                continue
            desc = r.get("description") or ""
            if (same_description and line.get("description") and desc == line["description"]) or \
                    (not same_description and not desc):
                return i
        return None

    for line in bom:
        i = find(line, same_description=True)
        if i is None:
            i = find(line, same_description=False)
        if i is None:
            out.append({"component_type": line.get("component_type"), "serial_no": "",
                        **{k: line.get(k) for k in BOM_FIELDS}})
            i = len(out) - 1
        else:
            for k in BOM_FIELDS:
                if not out[i].get(k) and line.get(k):
                    out[i][k] = line[k]
        used.add(i)

    bom_types = {line.get("component_type") for line in bom}
    survivors = []
    for i, r in enumerate(out):
        # every vehicle has a chassis, whichever model it is on: never stale
        if i in used or r.get("component_type") in (*bom_types, ComponentType.CHASSIS):
            survivors.append(r)
        elif r.get("serial_no"):
            raise ValueError(
                f"{r.get('component_type') or 'This part'} {r['serial_no']} does not fit the vehicle's "
                "current model. Remove it, or choose the model it belongs to, before saving.")
        # else: unserialised and its type has left the BOM entirely - a stale row from the old model.
    return survivors


def aadhaar_last4(value: str | None) -> str:
    """Last 4 digits only; spaces, dashes and masking (XXXX) are ignored. Blank stays blank."""
    if not (value or "").strip():
        return ""
    digits = re.sub(r"\D", "", value)
    if len(digits) < 4:
        raise ValueError("Aadhaar No: enter the last 4 digits")
    return digits[-4:]


def full_address(address=None, city=None, state=None, district=None, pin=None, country=None) -> str:
    """The parts that are filled in, in this order. A multi-line street address is flattened."""
    lines = []
    for part in (address, city, state, district, pin, country):
        lines += re.split(r"[\r\n]+", part or "")
    return ", ".join(filter(None, (line.strip(" ,\t") for line in lines)))
