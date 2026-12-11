# -*- coding: utf-8 -*-
"""
Delete the deprecated cron "FSM: Main timer survillance (DEPRECATED)" (numa_fsm.ir_cron_fsm_timers).

It came from ``data/fsm_data.xml``, which left the manifest in 2025-12 and is now deleted.
A data file that leaves the manifest does not take its records with it: the file was
``noupdate``, so the record stayed in every database installed before then. And it stayed
ACTIVE: the file's later ``active=False`` was never applied to them, for the same reason.
It runs ``fsm.timer.schedule_timers()`` -> ``_process_timers()`` every minute, alongside
"FSM: procesar timers" (``ir_cron_fsm_process_timers``), which does exactly that and is the
one that replaces it. Two crons firing the same due timers is at best wasted work and at
worst a timer event sent twice, so the record is removed rather than left inactive.

The row is locked with a waiting ``FOR UPDATE`` first: ``ir.cron.unlink`` takes a NOWAIT
lock and would abort the upgrade if a cron worker happened to be running it at that moment.
"""
import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {})
    cron = env.ref('numa_fsm.ir_cron_fsm_timers', raise_if_not_found=False)
    if not cron or cron._name != 'ir.cron':
        return
    cr.execute("SELECT id FROM ir_cron WHERE id = %s FOR UPDATE", [cron.id])
    action = cron.ir_actions_server_id
    cron.unlink()
    action.unlink()
    _logger.info("[numa_fsm] deprecated cron ir_cron_fsm_timers (id %s) deleted", cron.id)
