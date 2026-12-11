# -*- coding: utf-8 -*-
"""
A stored field that a module adds to a table with rows must be initialized on them.

numa_poly patched ``Registry.init_models`` to create the missing columns of the module
being installed with a raw ALTER TABLE, before Odoo's ``_auto_init``. Odoo decides that a
column is new -- and fills it on the existing rows with the field's default or compute --
only when the column is absent, so every such field stayed NULL on the rows already
there. The visible case was ``res.company.tz`` (added by ``resource``): NULL on every
fresh database with numa_poly, which made mrp crash on ``ZoneInfo(False)`` when it
planned a work order.

The fixture fields live on res.country (see ``ResCountryPolyInit``), whose rows base
loads long before numa_poly_test is installed.
"""
from odoo.tests.common import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestNewColumnInitialized(TransactionCase):

    def _null_count(self, column):
        self.env.cr.execute(
            "SELECT count(*) FROM res_country WHERE %s IS NULL" % column)  # noqa: S608 (fixed names)
        return self.env.cr.fetchone()[0]

    def test_01_default_fills_existing_rows(self):
        self.assertTrue(self.env['res.country'].search_count([]), "no country rows to check")
        self.assertEqual(self._null_count('poly_test_defaulted'), 0,
                         "the new column's default was not applied to the existing rows")

    def test_02_compute_fills_existing_rows(self):
        self.assertEqual(self._null_count('poly_test_computed'), 0,
                         "the new stored compute was not run on the existing rows")

    def test_03_company_timezone_is_set(self):
        """The case that was reported, when `resource` is installed."""
        company = self.env.company
        if 'tz' not in company._fields:
            self.skipTest("resource is not installed")
        self.assertTrue(company.tz, "res.company.tz stayed empty on install")
