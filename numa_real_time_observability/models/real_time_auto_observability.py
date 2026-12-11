# -*- coding: utf-8 -*-
##############################################################################
#
#    NUMA Extreme Systems (www.numaes.com)
#    Copyright (C) 2026
#
#    This program is free software: you can redistribute it and/or modify
#    it under the terms of the GNU Affero General Public License as
#    published by the Free Software Foundation, either version 3 of the
#    License, or (at your option) any later version.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU Affero General Public License for more details.
#
#    You should have received a copy of the GNU Affero General Public License
#    along with this program.  If not, see <http://www.gnu.org/licenses/>.
#
##############################################################################
"""Automatic change notifications for "observed" models.

The mixin (``real_time_notify``) is passive: each model decides when to notify. Some consumers
(e.g. dashboards) need to know that *any* record of a model changed, for models they do not own.
For them:

* a module declares the models it observes by extending
  ``real.time.observability.auto._rto_collect_observed_models()`` (call ``super()``), and calls
  ``_rto_refresh()`` when that set may have changed;
* every ``create`` / ``write`` / ``unlink`` of an observed model is counted per transaction;
* at commit, one bus message per changed model is sent to the channel
  ``observability/<model>``, type ``observability/changed``, payload ``{"model", "count"}``.

The payload carries no ids and no values: Odoo lets a client subscribe to any string channel,
so the message only says "something changed, reload what you show" and the client reloads
through the ORM, with its own access rights. Nothing is sent if the transaction rolls back
(the bus writes its messages in the same transaction and notifies after the commit).
"""
from odoo import api, models

CHANNEL_PREFIX = 'observability/'
NOTIFICATION_TYPE = 'observability/changed'
_PRECOMMIT_KEY = 'real_time_observability.auto.changed'

# Never observed: the bus itself and other technical models written on every request.
NEVER_OBSERVED = frozenset({
    'bus.bus', 'bus.presence', 'ir.logging', 'ir.cron', 'ir.cron.trigger', 'ir.cron.progress',
    'ir.attachment', 'ir.config_parameter', 'res.users.log', 'res.device', 'res.device.log',
})


class RealTimeAutoObservability(models.AbstractModel):
    _name = 'real.time.observability.auto'
    _description = 'Real-Time Observability: models notified automatically'

    @api.model
    def _rto_collect_observed_models(self):
        """Models whose changes are notified automatically. Extend it and add yours."""
        return set()

    @api.model
    @api.ormcache()
    def _rto_observed_models(self):
        return frozenset(self._rto_collect_observed_models()) - NEVER_OBSERVED

    @api.model
    def _rto_invalidate(self):
        """Forget the observed set (in every worker: the invalidation is signalled to the other workers)."""
        self.env.transaction.invalidate_ormcache()

    @api.model
    def _rto_refresh(self):
        """Call it when the observed set may have changed: invalidates only if it did, so that
        frequent edits that do not change it do not clear every worker's caches."""
        wanted = frozenset(self._rto_collect_observed_models()) - NEVER_OBSERVED
        if wanted != self._rto_observed_models():
            self._rto_invalidate()


class Base(models.AbstractModel):
    _inherit = 'base'

    def _rto_auto_changed(self, count):
        if not count or self._name not in self.env['real.time.observability.auto']._rto_observed_models():
            return
        cr = self.env.cr
        changed = cr.precommit.data.get(_PRECOMMIT_KEY)
        if changed is None:
            changed = cr.precommit.data[_PRECOMMIT_KEY] = {}
            env = self.env

            @cr.precommit.add
            def _send_changes():
                pending = cr.precommit.data.pop(_PRECOMMIT_KEY, {})
                bus = env['bus.bus'].sudo()
                for model_name, n in pending.items():
                    bus._sendone(CHANNEL_PREFIX + model_name, NOTIFICATION_TYPE,
                                 {'model': model_name, 'count': n})
        changed[self._name] = changed.get(self._name, 0) + count

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        records._rto_auto_changed(len(records))
        return records

    def write(self, vals):
        result = super().write(vals)
        self._rto_auto_changed(len(self))
        return result

    def unlink(self):
        count, model = len(self), self.browse()
        result = super().unlink()
        model._rto_auto_changed(count)
        return result
