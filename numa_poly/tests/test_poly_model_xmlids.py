# -*- coding: utf-8 -*-
"""
Every polymorphic model keeps the external id of its ``ir.model`` record.

Core gives ``model_<name>`` to a model only when ``model._module`` is the module being
installed. On a polymorphic model ``_module`` resolves through the injected bases and does not
name the defining module, so ``ir.model._reflect_models`` in numa_poly registers the id from
``_original_module``. It looked the record up with ``ir.model._get_id``, which sits in the
'stable' ormcache, and the model's own ``init`` (the base-row backfill) runs *before* the
reflection and had already asked for that id: the cache held ``None`` and the external id was
never written. Data files of the channel modules (``numa_conversation_engine.model_digital_event``)
then failed to install on a fresh database.
"""
from odoo.tests import tagged, TransactionCase

from odoo.addons.numa_poly.models.poly import _poly_is_polymorphic


@tagged('post_install', '-at_install')
class TestPolyModelXmlids(TransactionCase):

    def test_every_polymorphic_model_has_its_model_xmlid(self):
        installed = set(self.env['ir.module.module'].sudo().search(
            [('state', '=', 'installed')]).mapped('name'))
        checked = 0
        for name, model_cls in self.registry.items():
            if not _poly_is_polymorphic(model_cls) or model_cls._abstract or model_cls._transient:
                continue
            module = getattr(model_cls, '_original_module', None)
            if module not in installed:
                continue
            checked += 1
            xmlid = '%s.model_%s' % (module, name.replace('.', '_'))
            with self.subTest(model=name):
                self.assertTrue(
                    self.env['ir.model.data']._xmlid_to_res_id(xmlid, raise_if_not_found=False),
                    "%s has no external id %s" % (name, xmlid))
        self.assertTrue(checked, "no polymorphic model was checked")

    def test_acceptable_owners_are_all_real_models(self):
        """A lookup made before reflection must not be remembered as a missing model."""
        for name, model_cls in self.registry.items():
            if not _poly_is_polymorphic(model_cls) or model_cls._abstract or not model_cls._auto:
                continue
            with self.subTest(model=name):
                self.assertNotIn(None, self.env[name]._poly_acceptable_owner_ids())
