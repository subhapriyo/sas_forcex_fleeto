"""
Vehicle catalogue rules for Annex 1 / 1A (review 3-Dec-2026, decided 9-Dec-2026). Pure: no frappe.

    parse_product()  volt, Ah, chemistry and colour code out of a Konnect product name
    merge_bom()      the model's BOM lines onto a vehicle's component list, without duplicates
    aadhaar_last4()  keep only the last 4 digits of an Aadhaar number
"""

from __future__ import annotations

import re
from dataclasses import dataclass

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
        if i in used or r.get("component_type") in bom_types:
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
