# -*- coding: utf-8 -*-
"""
Leave the repair of the columns numa_poly left uninitialized to the backfill cron.

Before this version numa_poly created the column of every stored field a module added to
an existing table itself, ahead of Odoo's ``_auto_init``, so Odoo never initialized it on
the rows already there (see ``models/column_init_repair.py``). The repair needs every
module's fields, which a migration of numa_poly does not have: the modules loaded after
it are not in the registry yet. It is therefore marked pending here, with the upper
bound -- fields created from now on are initialized by Odoo -- and the backfill cron runs
it once, on a finished registry.
"""
import logging

_logger = logging.getLogger(__name__)

PARAM = 'numa_poly.column_init_repair'


def migrate(cr, version):
    if not version:
        return
    cr.execute("SELECT value FROM ir_config_parameter WHERE key = %s", [PARAM])
    row = cr.fetchone()
    if row and row[0].startswith('done'):
        return
    cr.execute("SELECT now() at time zone 'UTC'")
    until = cr.fetchone()[0]
    value = 'pending %s' % until.strftime('%Y-%m-%d %H:%M:%S')
    cr.execute("""
        INSERT INTO ir_config_parameter (key, value, create_uid, create_date, write_uid, write_date)
        VALUES (%s, %s, 1, now() at time zone 'UTC', 1, now() at time zone 'UTC')
        ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value
    """, [PARAM, value])
    _logger.info("[poly] column init repair marked %s; the backfill cron runs it.", value)
