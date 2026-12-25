"""
Shared vocabulary for the ForceX FLEETO module.

Why a constants file?
    Every status, component type and settlement action is spelled exactly
    once here. DocType Select options, Python rules and tests all import
    from this file, so a typo like "Lead Acid" vs "Lead-Acid" can never
    silently break routing.

Rule of thumb for future edits:
    If you add a value here, also add it to the matching DocType Select
    field (see the docs, section "DocType field reference") and run the
    test-suite — tests/test_constants_sync.py will tell you if you forgot.
"""

from enum import Enum


class StrEnum(str, Enum):  # noqa: UP042 - keep: enum.StrEnum would change str() of members in f-strings
    """Enum whose members compare equal to their string value.

    Frappe stores Select fields as plain strings, so `doc.status == Status.OPEN`
    must work without `.value` everywhere.
    """

    def __str__(self) -> str:  # pragma: no cover - trivial
        return self.value

    @classmethod
    def values(cls) -> list[str]:
        return [m.value for m in cls]


# --------------------------------------------------------------------------
# Ticket classification
# --------------------------------------------------------------------------
class TicketType(StrEnum):
    SERVICE = "Service"      # blue track in the FLEETO process-flow slide
    WARRANTY = "Warranty"    # yellow track


class ClaimFor(StrEnum):
    """Who is raising a warranty claim (deck slide 5/6).

    Each value decides which invoice must be attached (see EVIDENCE_RULES).
    """

    CUSTOMER = "Customer Claim"
    INSTORE_DEALER = "Instore - Dealer"
    INSTORE_DISTRIBUTOR = "Instore - Distributor"
    INSTORE_CNF = "Instore - C&F"  # review 3-Dec-2026


class ComponentType(StrEnum):
    LEAD_ACID_BATTERY = "Lead-Acid Battery"
    LITHIUM_BATTERY = "Lithium-Ion Battery"
    LITHIUM_CHARGER = "Lithium Charger"
    LEAD_CHARGER = "Lead Charger"
    MOTOR = "Motor"
    CONTROLLER = "Controller"
    CHASSIS = "Chassis"
    IOT = "IOT Device"
    # Cosmetic/body and mechanical parts (Annex 1A, 15-Dec-2026) - no bench check or supplier
    # lane of their own, so they route through the factory workbench like Other.
    COLOUR_PART = "Colour Part"
    BLACK_PART = "Black Part"
    MECHANICAL_PART = "Mechanical Part"
    ELECTRICAL_PART = "Electrical Part"
    ACCESSORIES = "Accessories"
    OTHER = "Other"
    # BOM-sheet specific item names (Annex 3 BOM, 25-Dec-2026): no bench check or
    # supplier lane of their own, so they route through the factory workbench like Other.
    BATTERY_1 = 'Battery 1'
    BATTERY_2 = 'Battery 2'
    BATTERY_3 = 'Battery 3'
    BATTERY_4 = 'Battery 4'
    BATTERY_5 = 'Battery 5'
    BATTERY_6 = 'Battery 6'
    CHARGER = 'Charger'
    IOT_ITEM = 'IOT'
    NOZZLE = 'Nozzle'
    N_12_14_INCH_SPANNER = "12'' &14'' Inch Spanner"
    N_17_19_INCH_SPANNER = "17'' &19'' Inch Spanner"
    GEAR_SWITCH = 'Gear Switch'
    N_4_ALLEN_KEY = "4'' Allen Key"
    N_5_ALLEN_KEY = "5'' Allen Key"
    ANTI_THEFT_SENSOR = 'Anti Theft Sensor'
    SWING_COVER_AXLE_NUT = 'Swing Cover Axle & Nut'
    FRONT_AXLE_BUSH = 'Front Axle & Bush'
    REAR_RACK = 'Rear Rack'
    BATTERY_CONNECTOR = 'Battery Connector'
    BATTERY_WIRE = 'Battery Wire'
    BEARING_PARTS = 'Bearing Parts'
    CHARGING_SOCKET = 'Charging Socket'
    CONVERTER = 'Converter'
    SEAT = 'Seat'
    INDICATOR_LIGHT = 'Indicator Light'
    FLASHER = 'Flasher'
    SUSPENSION = 'Suspension'
    SWING_COVER = 'Swing Cover'
    SWING_COVER_BLACK_PARTS = 'Swing Cover Black Parts'
    GENTS_FOOT_REST = 'Gents Foot Rest'
    FOOT_PANEL = 'Foot Panel'
    MAT = 'Mat'
    REAR_WHEEL_COVER = 'Rear Wheel Cover'
    BRAKE_CALIPER = 'Brake Caliper'
    DISC_PLATE = 'Disc Plate'
    DISC_BOLT = 'Disc Bolt'
    FRONT_COVER = 'Front Cover'
    FRONT_FENDER = 'Front Fender'
    COLOUR_MUDGUARDS = 'Colour Mudguards'
    FRONT_SHOCKER_WITH_HOSE_PIPE_CLIPS = 'Front Shocker With Hose Pipe Clips'
    BLACK_PARTS = 'Black Parts'
    FRONT_VIZER = 'Front Vizer'
    CLAMP_BAR_FOR_VIZER = 'Clamp Bar For Vizer'
    VIZER_DECORATION = 'Vizer Decoration'
    FRONT_CLAIM = 'Front Claim'
    RIM = 'Rim'
    HANDLE = 'Handle'
    COLOUR_HEAD_LIGHT_COVER = 'Colour Head Light Cover'
    HEAD_LIGHT_DECORATION = 'Head Light Decoration'
    SWITCH_HEAD_LIGHT = 'Switch Head Light'
    BAG_HOOK = 'Bag Hook'
    COLOURS_BAG_HOOK_COVER = 'Colours Bag Hook Cover'
    HORN = 'Horn'
    SWITCH_HORN = 'Switch Horn'
    BRAKE_LEVER = 'Brake Lever'
    GRIPS_COVER = 'Grips & Cover'
    LICENSE_CARD = 'License Card'
    KEY_LOCK = 'Key Lock'
    MAIN_WIRE = 'Main Wire'
    DUBBLE_STAND = 'Dubble Stand'
    STAND_RUBBER = 'Stand Rubber'
    STAND_SPRING = 'Stand Spring'
    MCB = 'MCB'
    CLAMP_BAR_FOR_MOTOR_DRUM = 'Clamp Bar For Motor Drum'
    BALL_BEARING = 'Ball Bearing'
    BIG_SIDE_PARTS = 'Big Side Parts'
    BRAKE_WIRE = 'Brake Wire'
    DRUM = 'Drum'
    REAR_FENDER = 'Rear Fender'
    CONTROLLER_COVER = 'Controller Cover'
    MIRROR = 'Mirror'
    RED_REFLECTOR = 'Red Reflector'
    REAR_SHOCKER = 'Rear Shocker'
    ZIP_TIE = 'Zip Tie'
    THROTTLE = 'Throttle'
    SEAT_BUCKET = 'Seat Bucket'
    BUCKET_COVER = 'Bucket Cover'
    SEAT_LOCK_WIRE = 'Seat Lock Wire'
    SEAT_LOCK = 'Seat Lock'
    YELLOW_REFLECTOR = 'Yellow Reflector'
    SINGLE_STAND = 'Single Stand'
    STAND_SENSOR = 'Stand Sensor'
    BUSH_SMALL_BIG = 'Bush Small & Big'
    FOOT_PANEL_COVER = 'Foot Panel Cover'
    COLOUR_METER_COVER = 'Colour Meter Cover'
    METER_DECORATION = 'Meter Decoration'
    METER = 'Meter'
    TAIL_LIGHT = 'Tail Light'
    TOOL_KIT_BAG = 'Tool Kit Bag'
    TOOL_BOX = 'Tool Box'
    TOOL_BOX_POCKET = 'Tool Box Pocket'
    INDICATOR_SWITCH = 'Indicator Switch'
    USB = 'USB'
    VIN_COVER = 'Vin Cover'

class WarrantyRoute(StrEnum):
    """The three swim-lanes of the warranty matrix (SOW section 2)."""

    LEAD_ACID = "Lead-Acid Bench Check"
    SUPPLIER = "Supplier RMA (Lithium)"
    FACTORY = "Factory Workbench"


# Component -> route. Lithium *chargers* follow the supplier lane too
# (deck: "Lithium Battery and Charger"); lead chargers stay in the factory.
COMPONENT_ROUTE: dict[str, WarrantyRoute] = {
    ComponentType.LEAD_ACID_BATTERY: WarrantyRoute.LEAD_ACID,
    ComponentType.LITHIUM_BATTERY: WarrantyRoute.SUPPLIER,
    ComponentType.LITHIUM_CHARGER: WarrantyRoute.SUPPLIER,
    ComponentType.LEAD_CHARGER: WarrantyRoute.FACTORY,
    ComponentType.MOTOR: WarrantyRoute.FACTORY,
    ComponentType.CONTROLLER: WarrantyRoute.FACTORY,
    ComponentType.CHASSIS: WarrantyRoute.FACTORY,
    ComponentType.IOT: WarrantyRoute.FACTORY,
    ComponentType.COLOUR_PART: WarrantyRoute.FACTORY,
    ComponentType.BLACK_PART: WarrantyRoute.FACTORY,
    ComponentType.MECHANICAL_PART: WarrantyRoute.FACTORY,
    ComponentType.ELECTRICAL_PART: WarrantyRoute.FACTORY,
    ComponentType.ACCESSORIES: WarrantyRoute.FACTORY,
    ComponentType.OTHER: WarrantyRoute.FACTORY,
    ComponentType.BATTERY_1: WarrantyRoute.FACTORY,
    ComponentType.BATTERY_2: WarrantyRoute.FACTORY,
    ComponentType.BATTERY_3: WarrantyRoute.FACTORY,
    ComponentType.BATTERY_4: WarrantyRoute.FACTORY,
    ComponentType.BATTERY_5: WarrantyRoute.FACTORY,
    ComponentType.BATTERY_6: WarrantyRoute.FACTORY,
    ComponentType.CHARGER: WarrantyRoute.FACTORY,
    ComponentType.IOT_ITEM: WarrantyRoute.FACTORY,
    ComponentType.NOZZLE: WarrantyRoute.FACTORY,
    ComponentType.N_12_14_INCH_SPANNER: WarrantyRoute.FACTORY,
    ComponentType.N_17_19_INCH_SPANNER: WarrantyRoute.FACTORY,
    ComponentType.GEAR_SWITCH: WarrantyRoute.FACTORY,
    ComponentType.N_4_ALLEN_KEY: WarrantyRoute.FACTORY,
    ComponentType.N_5_ALLEN_KEY: WarrantyRoute.FACTORY,
    ComponentType.ANTI_THEFT_SENSOR: WarrantyRoute.FACTORY,
    ComponentType.SWING_COVER_AXLE_NUT: WarrantyRoute.FACTORY,
    ComponentType.FRONT_AXLE_BUSH: WarrantyRoute.FACTORY,
    ComponentType.REAR_RACK: WarrantyRoute.FACTORY,
    ComponentType.BATTERY_CONNECTOR: WarrantyRoute.FACTORY,
    ComponentType.BATTERY_WIRE: WarrantyRoute.FACTORY,
    ComponentType.BEARING_PARTS: WarrantyRoute.FACTORY,
    ComponentType.CHARGING_SOCKET: WarrantyRoute.FACTORY,
    ComponentType.CONVERTER: WarrantyRoute.FACTORY,
    ComponentType.SEAT: WarrantyRoute.FACTORY,
    ComponentType.INDICATOR_LIGHT: WarrantyRoute.FACTORY,
    ComponentType.FLASHER: WarrantyRoute.FACTORY,
    ComponentType.SUSPENSION: WarrantyRoute.FACTORY,
    ComponentType.SWING_COVER: WarrantyRoute.FACTORY,
    ComponentType.SWING_COVER_BLACK_PARTS: WarrantyRoute.FACTORY,
    ComponentType.GENTS_FOOT_REST: WarrantyRoute.FACTORY,
    ComponentType.FOOT_PANEL: WarrantyRoute.FACTORY,
    ComponentType.MAT: WarrantyRoute.FACTORY,
    ComponentType.REAR_WHEEL_COVER: WarrantyRoute.FACTORY,
    ComponentType.BRAKE_CALIPER: WarrantyRoute.FACTORY,
    ComponentType.DISC_PLATE: WarrantyRoute.FACTORY,
    ComponentType.DISC_BOLT: WarrantyRoute.FACTORY,
    ComponentType.FRONT_COVER: WarrantyRoute.FACTORY,
    ComponentType.FRONT_FENDER: WarrantyRoute.FACTORY,
    ComponentType.COLOUR_MUDGUARDS: WarrantyRoute.FACTORY,
    ComponentType.FRONT_SHOCKER_WITH_HOSE_PIPE_CLIPS: WarrantyRoute.FACTORY,
    ComponentType.BLACK_PARTS: WarrantyRoute.FACTORY,
    ComponentType.FRONT_VIZER: WarrantyRoute.FACTORY,
    ComponentType.CLAMP_BAR_FOR_VIZER: WarrantyRoute.FACTORY,
    ComponentType.VIZER_DECORATION: WarrantyRoute.FACTORY,
    ComponentType.FRONT_CLAIM: WarrantyRoute.FACTORY,
    ComponentType.RIM: WarrantyRoute.FACTORY,
    ComponentType.HANDLE: WarrantyRoute.FACTORY,
    ComponentType.COLOUR_HEAD_LIGHT_COVER: WarrantyRoute.FACTORY,
    ComponentType.HEAD_LIGHT_DECORATION: WarrantyRoute.FACTORY,
    ComponentType.SWITCH_HEAD_LIGHT: WarrantyRoute.FACTORY,
    ComponentType.BAG_HOOK: WarrantyRoute.FACTORY,
    ComponentType.COLOURS_BAG_HOOK_COVER: WarrantyRoute.FACTORY,
    ComponentType.HORN: WarrantyRoute.FACTORY,
    ComponentType.SWITCH_HORN: WarrantyRoute.FACTORY,
    ComponentType.BRAKE_LEVER: WarrantyRoute.FACTORY,
    ComponentType.GRIPS_COVER: WarrantyRoute.FACTORY,
    ComponentType.LICENSE_CARD: WarrantyRoute.FACTORY,
    ComponentType.KEY_LOCK: WarrantyRoute.FACTORY,
    ComponentType.MAIN_WIRE: WarrantyRoute.FACTORY,
    ComponentType.DUBBLE_STAND: WarrantyRoute.FACTORY,
    ComponentType.STAND_RUBBER: WarrantyRoute.FACTORY,
    ComponentType.STAND_SPRING: WarrantyRoute.FACTORY,
    ComponentType.MCB: WarrantyRoute.FACTORY,
    ComponentType.CLAMP_BAR_FOR_MOTOR_DRUM: WarrantyRoute.FACTORY,
    ComponentType.BALL_BEARING: WarrantyRoute.FACTORY,
    ComponentType.BIG_SIDE_PARTS: WarrantyRoute.FACTORY,
    ComponentType.BRAKE_WIRE: WarrantyRoute.FACTORY,
    ComponentType.DRUM: WarrantyRoute.FACTORY,
    ComponentType.REAR_FENDER: WarrantyRoute.FACTORY,
    ComponentType.CONTROLLER_COVER: WarrantyRoute.FACTORY,
    ComponentType.MIRROR: WarrantyRoute.FACTORY,
    ComponentType.RED_REFLECTOR: WarrantyRoute.FACTORY,
    ComponentType.REAR_SHOCKER: WarrantyRoute.FACTORY,
    ComponentType.ZIP_TIE: WarrantyRoute.FACTORY,
    ComponentType.THROTTLE: WarrantyRoute.FACTORY,
    ComponentType.SEAT_BUCKET: WarrantyRoute.FACTORY,
    ComponentType.BUCKET_COVER: WarrantyRoute.FACTORY,
    ComponentType.SEAT_LOCK_WIRE: WarrantyRoute.FACTORY,
    ComponentType.SEAT_LOCK: WarrantyRoute.FACTORY,
    ComponentType.YELLOW_REFLECTOR: WarrantyRoute.FACTORY,
    ComponentType.SINGLE_STAND: WarrantyRoute.FACTORY,
    ComponentType.STAND_SENSOR: WarrantyRoute.FACTORY,
    ComponentType.BUSH_SMALL_BIG: WarrantyRoute.FACTORY,
    ComponentType.FOOT_PANEL_COVER: WarrantyRoute.FACTORY,
    ComponentType.COLOUR_METER_COVER: WarrantyRoute.FACTORY,
    ComponentType.METER_DECORATION: WarrantyRoute.FACTORY,
    ComponentType.METER: WarrantyRoute.FACTORY,
    ComponentType.TAIL_LIGHT: WarrantyRoute.FACTORY,
    ComponentType.TOOL_KIT_BAG: WarrantyRoute.FACTORY,
    ComponentType.TOOL_BOX: WarrantyRoute.FACTORY,
    ComponentType.TOOL_BOX_POCKET: WarrantyRoute.FACTORY,
    ComponentType.INDICATOR_SWITCH: WarrantyRoute.FACTORY,
    ComponentType.USB: WarrantyRoute.FACTORY,
    ComponentType.VIN_COVER: WarrantyRoute.FACTORY,
}


class InspectionFinding(StrEnum):
    FOUND_OK = "Found OK"
    REPAIRABLE = "Repairable"
    IRREPARABLE = "Irreparable"


class SettlementAction(StrEnum):
    SAME_RETURN = "Same Return"              # no fault / cleaned & recharged
    REPAIR_RETURN = "Repair & Same Return"   # fixed on factory workbench
    SUPPLIER_RMA = "Send to Supplier"        # lithium lane
    CREDIT_NOTE = "Issue Credit Note"
    REPLACE = "Replace Unit"                 # NEVER for lead-acid (MD directive)
    REJECT = "Reject Claim"


# --------------------------------------------------------------------------
# Ticket lifecycle statuses (one Select field, two tracks)
# --------------------------------------------------------------------------
class Status(StrEnum):
    DRAFT = "Draft"
    OPEN = "Open"                              # ticket confirmed / raised
    # --- service track (review sheet Comments_031226: one stage per column) ---
    REPLIED = "Replied"                        # CRM's first response to the customer
    ASSIGNED_TECH_CO = "Assigned to Tech Coordinator"
    TECH_CO_REPLIED = "Tech Co Replied"        # the Tech Coordinator's first response
    VISIT_SCHEDULED = "Visit Scheduled"        # set by a technician booking
    VISITED = "Visited"                        # set by submitting the job card
    JOB_EXPENSE = "Job Expense"                # set by the technician's expense form (Annex 2)
    RESOLVED = "Resolved"
    # --- warranty track ---
    MATERIAL_RECEIVED = "Material Received"
    GOODWILL_PENDING = "Goodwill Approval Pending"
    UNDER_INSPECTION = "Under Inspection"
    AT_SUPPLIER = "At Supplier"
    RECEIVED_FROM_SUPPLIER = "Received from Supplier"
    CREDIT_NOTE_PENDING = "Credit Note Pending"
    READY_TO_DISPATCH = "Ready to Dispatch"
    DISPATCHED = "Dispatched"
    DELIVERED = "Delivered"
    # --- shared tail ---
    FEEDBACK_PENDING = "Feedback Pending"
    REJECTED = "Claim Rejected"
    CLOSED = "Closed"


class PartState(StrEnum):
    """Where ONE claimed part is. The ticket's stage is worked out from all of them
    (services/claim_parts.ticket_stage)."""

    NEW = "New"                         # listed on the claim, part not yet received
    TO_INSPECT = "To Inspect"           # in warranty (or goodwill approved): needs an inspection
    GOODWILL = "Goodwill Pending"       # out of warranty, goodwill asked: Operations Head decides
    TO_SUPPLIER = "To Send to Supplier" # inspection chose Send to Supplier; RMA not sent yet
    AT_SUPPLIER = "At Supplier"
    FROM_SUPPLIER = "Received from Supplier"
    TO_RETURN = "To Return"             # repaired, found OK or replaced: goes back to the dealer
    CREDITED = "Credit Note"            # settled by a credit note
    REJECTED = "Rejected"


class CallStatus(StrEnum):
    """Status of one row in the Customer Feedback queue (Screens 7/8)."""

    QUEUED = "Queued"
    ON_HOLD = "Call Back Later"
    COMPLETED = "Completed"
    UNREACHABLE = "Unreachable"
    DECLINED = "Customer Declined"


class CallOutcome(StrEnum):
    """What the executive selects on the call form (Screen 8)."""

    CONNECTED = "Connected"
    NOT_REACHABLE = "Not Reachable"
    CALL_BACK_LATER = "Call Back Later"
    DECLINED = "Customer Declined"


class AnswerType(StrEnum):
    STAR = "Star rating (1-5)"
    YES_NO_MAYBE = "Yes / No / Maybe"
    YES_NO = "Yes / No"
    TEXT = "Free text"


# The 11 roles listed in the FRD deck (slide 4). Created as fixtures.
ROLES = [
    "FX CRM",
    "FX Coordinator",
    "FX Technical Coordinator",
    "FX Warranty Service Head",
    "FX Operations Head",
    "FX Business Partner",
    # Business Partner tiers (added 13-Nov-2026); FX Business Partner stays for common access
    "FX C&F",
    "FX Distributor",
    "FX Dealer",
    "FX Sales Team",
    "FX ASM",
    "FX RSM",
    "FX Sales Head",
    "FX Spare Store",
    "FX Service Engineer",  # field technicians: job cards and job expenses (review 3-Dec-2026)
]
