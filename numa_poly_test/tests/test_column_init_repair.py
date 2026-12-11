# -*- coding: utf-8 -*-
"""
The repair of the columns numa_poly used to leave NULL (models/column_init_repair.py).

The fixture fields on res.country (``ResCountryPolyInit``) were added by this module, after
numa_poly, to rows that base created long before. The test puts them back in the state the
defect left them in -- NULL on those rows -- and checks what the repair touches and what it
must leave alone: a row written after the field existed may hold a NULL somebody chose.
"""
from odoo.tests.common import TransactionCase, tagged

DEFAULTED = 'res.country.poly_test_defaulted'
COMPUTED = 'res.country.poly_test_computed'


@tagged('post_install', '-at_install')
class TestColumnInitRepair(TransactionCase):

    def setUp(self):
        super().setUp()
        cr = self.env.cr
        cr.execute("SELECT id FROM res_country ORDER BY id LIMIT 3")
        self.untouched_a, self.untouched_b, self.written = [r[0] for r in cr.fetchall()]
        self.ids = [self.untouched_a, self.untouched_b, self.written]
        self.env.flush_all()
        cr.execute("UPDATE res_country SET poly_test_defaulted = NULL, poly_test_computed = NULL "
                   "WHERE id = ANY(%s)", [self.ids])
        # Somebody wrote this row after the fields existed.
        cr.execute("UPDATE res_country SET write_date = now() at time zone 'UTC' + interval '1 day' "
                   "WHERE id = %s", [self.written])
        cr.execute("SELECT id, write_date FROM res_country WHERE id = ANY(%s)", [self.ids])
        self.stamps = dict(cr.fetchall())
        self.env.invalidate_all()

    def _values(self, column):
        self.env.cr.execute("SELECT id, %s FROM res_country WHERE id = ANY(%%s)" % column,  # noqa: S608
                            [self.ids])
        return dict(self.env.cr.fetchall())

    def _entry(self, report, name):
        return next(e for e in report if e['field'] == name)

    def test_01_dry_run_reports_and_changes_nothing(self):
        report = self.env['ir.poly_base']._poly_column_init_repair(
            apply=False, field_names={DEFAULTED, COMPUTED})
        defaulted = self._entry(report, DEFAULTED)
        self.assertEqual((defaulted['null_before'], defaulted['eligible'], defaulted['ambiguous']),
                         (3, 2, 1))
        self.assertEqual(defaulted['repaired'], 2, "the dry run must measure what it would set")
        self.assertEqual(set(self._values('poly_test_defaulted').values()), {None},
                         "a dry run wrote to the database")

    def test_02_default_applied_only_to_untouched_rows(self):
        self.env['ir.poly_base']._poly_column_init_repair(apply=True, field_names={DEFAULTED})
        values = self._values('poly_test_defaulted')
        self.assertEqual(values[self.untouched_a], 'initialized')
        self.assertEqual(values[self.untouched_b], 'initialized')
        self.assertIsNone(values[self.written],
                          "a row written after the field existed was overwritten")

    def test_03_readonly_compute_recomputed_on_every_old_row(self):
        self.env['ir.poly_base']._poly_column_init_repair(apply=True, field_names={COMPUTED})
        values = self._values('poly_test_computed')
        for country in self.env['res.country'].browse(self.ids):
            self.assertEqual(values[country.id], 'computed-%s' % country.code)

    def test_04_write_date_is_kept(self):
        self.env['ir.poly_base']._poly_column_init_repair(
            apply=True, field_names={DEFAULTED, COMPUTED})
        self.env.cr.execute("SELECT id, write_date FROM res_country WHERE id = ANY(%s)",
                            [self.ids])
        self.assertEqual(dict(self.env.cr.fetchall()), self.stamps)

    def test_05_cron_runs_it_once(self):
        Param = self.env['ir.config_parameter'].sudo()
        Param.set_param('numa_poly.column_init_repair', 'pending')
        self.env['ir.poly_base']._cron_poly_backfill_pending()
        self.assertTrue(Param.get_param('numa_poly.column_init_repair').startswith('done'))
        self.assertEqual(self._values('poly_test_defaulted')[self.untouched_a], 'initialized')
