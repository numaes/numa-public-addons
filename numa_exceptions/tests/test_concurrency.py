# -*- coding: utf-8 -*-
# Part of NUMA Extreme Systems. See LICENSE file for full copyright and licensing details.
"""A concurrency failure is Odoo's to retry: it is not recorded as a system error.

A scheduled action that loses a serialization conflict, a deadlock or a lock
runs again at its next call, and the cron runner already logs it. Recording it
as an exception filled the log with conflicts nobody needs to act on.

On the request side there is nothing to guard on 20.0: the module hooks
``ir.http._handle_error``, which ``odoo.http.router._update_served_exception``
calls only once ``odoo.http.retrying.retrying`` has given up.
"""
from unittest.mock import patch

from psycopg2 import errors

from odoo.addons.base.models.ir_cron import IrCron as BaseIrCron
from odoo.addons.base.tests.common import BaseCommon
from odoo.exceptions import ConcurrencyError

from ..models import ir_cron as ir_cron_module

CONCURRENCY_ERRORS = (
    errors.SerializationFailure,
    errors.LockNotAvailable,
    errors.DeadlockDetected,
    ConcurrencyError,
)


class TestCronConcurrency(BaseCommon):

    def _callback_raising(self, exc):
        def failing_callback(self_, cron_name, server_action_id):
            raise exc
        cron = self.env['ir.cron'].sudo().search([], limit=1)
        with patch.object(BaseIrCron, '_callback', failing_callback), \
                patch.object(ir_cron_module, 'register_exception',
                             return_value='EXC-TEST') as register:
            with self.assertRaises(type(exc)):
                cron._callback(cron.cron_name, cron.ir_actions_server_id.id)
        return register

    def test_cron_does_not_record_concurrency_errors(self):
        for error_class in CONCURRENCY_ERRORS:
            with self.subTest(error=error_class.__name__):
                register = self._callback_raising(error_class('concurrent update'))
                register.assert_not_called()

    def test_cron_records_an_unexpected_error(self):
        register = self._callback_raising(RuntimeError('boom'))
        register.assert_called_once()
        self.assertTrue(register.call_args.args[0].startswith('CRON '))
