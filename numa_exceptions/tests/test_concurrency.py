# -*- coding: utf-8 -*-
"""A concurrency failure is Odoo's to retry: it is neither wrapped nor recorded.

``ir.http._dispatch`` runs inside ``odoo.service.model.retrying``, which rolls
back and replays the request when PostgreSQL reports a serialization failure,
a deadlock or a lock it could not take. Wrapping that error into a UserError
before it got there turned a transparent retry into a "System error EXC..."
popup for the user.
"""
from unittest.mock import patch

from psycopg2 import errors

from odoo.addons.base.models.ir_cron import ir_cron as BaseIrCron
from odoo.addons.base.models.ir_http import IrHttp as BaseIrHttp
from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged

from ..models import exceptions as capture

CONCURRENCY_ERRORS = (errors.SerializationFailure, errors.LockNotAvailable, errors.DeadlockDetected)


@tagged('post_install', '-at_install')
class TestConcurrencyErrors(TransactionCase):

    def _dispatch_raising(self, exc):
        def failing_dispatch(cls, endpoint):
            raise exc
        with patch.object(BaseIrHttp, '_dispatch', classmethod(failing_dispatch)), \
                patch.object(capture, 'register_exception', return_value='EXC-TEST') as register:
            try:
                self.env['ir.http']._dispatch(None)
            except Exception as raised:  # noqa: BLE001 - the test inspects it
                return raised, register
        self.fail("_dispatch did not raise")

    def test_dispatch_lets_concurrency_errors_reach_the_retry(self):
        for error_class in CONCURRENCY_ERRORS:
            with self.subTest(error=error_class.__name__):
                exc = error_class('could not serialize access due to concurrent update')
                raised, register = self._dispatch_raising(exc)
                self.assertIs(raised, exc, "the error must reach odoo.service.model.retrying untouched")
                register.assert_not_called()

    def test_dispatch_still_wraps_an_unexpected_error(self):
        with self.assertLogs('odoo.addons.numa_exceptions.models.exceptions', 'ERROR'):
            raised, register = self._dispatch_raising(RuntimeError('boom'))
        self.assertIsInstance(raised, UserError)
        self.assertIn('EXC-TEST', str(raised))
        register.assert_called_once()

    def _callback_raising(self, exc):
        def failing_callback(self_, cron_name, server_action_id):
            raise exc
        cron = self.env['ir.cron'].search([], limit=1)
        with patch.object(BaseIrCron, '_callback', failing_callback), \
                patch.object(capture, 'register_exception', return_value='EXC-TEST') as register:
            with self.assertRaises(type(exc)):
                cron._callback(cron.cron_name, cron.ir_actions_server_id.id)
        return register

    def test_cron_does_not_record_concurrency_errors(self):
        for error_class in CONCURRENCY_ERRORS:
            with self.subTest(error=error_class.__name__):
                register = self._callback_raising(error_class('concurrent update'))
                register.assert_not_called()

    def test_cron_records_an_unexpected_error(self):
        """The 18.0 cron runner no longer calls _handle_callback_exception,
        so cron failures had stopped being recorded at all."""
        register = self._callback_raising(RuntimeError('boom'))
        register.assert_called_once()
        self.assertTrue(register.call_args.args[0].startswith('CRON '))
