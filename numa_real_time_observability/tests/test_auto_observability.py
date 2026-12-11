# -*- coding: utf-8 -*-
import json
from unittest.mock import patch

from odoo.tests import TransactionCase, tagged

from odoo.addons.numa_real_time_observability.models.real_time_auto_observability import (
    NOTIFICATION_TYPE, RealTimeAutoObservability,
)


@tagged('post_install', '-at_install')
class TestAutoObservability(TransactionCase):

    def setUp(self):
        super().setUp()
        patcher = patch.object(RealTimeAutoObservability, '_rto_collect_observed_models',
                               lambda self: {'res.partner', 'bus.bus'})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.Auto = self.env['real.time.observability.auto']
        self.Auto._rto_invalidate()
        self.addCleanup(self.Auto._rto_invalidate)
        self.env['bus.bus'].sudo().search([]).unlink()
        self.env.cr.flush()

    def messages(self):
        """The 'changed' messages written to the bus by the transaction so far."""
        self.env.cr.flush()  # runs the precommit hooks, as a commit would
        result = []
        for bus in self.env['bus.bus'].sudo().search([]):
            message = json.loads(bus.message)
            if message['type'] == NOTIFICATION_TYPE:
                result.append((json.loads(bus.channel)[1], message['payload']))
        return result

    def test_one_message_per_model_and_transaction(self):
        partners = self.env['res.partner'].create([{'name': 'A'}, {'name': 'B'}, {'name': 'C'}])
        partners[0].write({'name': 'A2'})
        self.env['res.partner'].create({'name': 'D'}).unlink()
        self.assertEqual(self.messages(), [
            ('observability/res.partner', {'model': 'res.partner', 'count': 6}),
        ])

    def test_models_not_observed_are_silent(self):
        self.env['res.partner.category'].create({'name': 'Tag'})
        self.assertEqual(self.messages(), [])

    def test_never_observed_even_if_declared(self):
        self.assertNotIn('bus.bus', self.Auto._rto_observed_models())

    def test_a_new_transaction_starts_counting_again(self):
        self.env['res.partner'].create({'name': 'A'})
        self.assertEqual(len(self.messages()), 1)
        self.env['res.partner'].create({'name': 'B'})
        self.assertEqual([m[1]['count'] for m in self.messages()], [1, 1])
