# -*- coding: utf-8 -*-
# Part of NUMA Extreme Systems. See LICENSE file for full copyright and licensing details.

from odoo import models
from odoo.exceptions import ConcurrencyError
from odoo.sql_db import PG_CONCURRENCY_EXCEPTIONS_TO_RETRY

from .exceptions import register_exception

# The failures odoo.http.retrying.retrying replays instead of reporting.
CONCURRENCY_EXCEPTIONS = PG_CONCURRENCY_EXCEPTIONS_TO_RETRY + (ConcurrencyError,)


class IrCron(models.Model):
    _inherit = 'ir.cron'

    def _callback(self, cron_name, server_action_id):
        """Log the failures of a scheduled action before letting them through.

        ``_callback`` is what the 20.0 cron runner (``ir.cron._run_job``) calls
        for each run of a job. A concurrency failure (serialization failure,
        deadlock, unavailable lock) is not recorded: the job runs again at its
        next call, and the runner already logs it.
        """
        try:
            return super()._callback(cron_name, server_action_id)
        except CONCURRENCY_EXCEPTIONS:
            raise
        except Exception as error:
            register_exception(
                'CRON %s' % (cron_name or '<unknown>'),
                'ir.cron._callback',
                {'cron_name': cron_name, 'server_action_id': server_action_id},
                self.env.cr.dbname,
                self.env.uid,
                error,
            )
            raise
