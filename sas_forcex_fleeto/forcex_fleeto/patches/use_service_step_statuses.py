"""Add the service-step Helpdesk statuses (9 Dec) and move existing tickets onto them.

Patches run before after_migrate, so the statuses are created here first.
"""

from sas_forcex_fleeto.forcex_fleeto import install
from sas_forcex_fleeto.forcex_fleeto.patches import sync_helpdesk_status


def execute():
    install.ensure_helpdesk_statuses()
    sync_helpdesk_status.execute()
