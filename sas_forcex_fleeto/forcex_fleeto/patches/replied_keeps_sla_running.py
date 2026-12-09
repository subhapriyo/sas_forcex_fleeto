"""Replied no longer pauses the SLA clock (client, 9 Dec): set its category to Open, then
bring tickets' stored status category in line. Patches run before after_migrate, hence here.
"""

from sas_forcex_fleeto.forcex_fleeto import install
from sas_forcex_fleeto.forcex_fleeto.patches import sync_helpdesk_status


def execute():
    install.ensure_helpdesk_statuses()
    sync_helpdesk_status.execute()
