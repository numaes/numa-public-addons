# -*- coding: utf-8 -*-
"""
x2many fields of a polymorphic base, written on an EXISTING concrete record.

The failure this guards against was silent: on 20.0, writing
``pln_required_resource_ids`` on an existing ``project.task`` returned True and
stored nothing, so every edit of "Required Resources" on the task form was lost.
Setting the field at create worked, which is why the tests that only created
records never noticed.

The mechanism: Odoo merges the attributes of same-named fields along the MRO, so the
related field numa_poly declares on the concrete model inherited the base field's
``relation``/``column1``/``column2``. Odoo 20's ``Many2many.write_batch`` treats every
field registered on the same relation as a sibling and calls ``modified`` on it; the
sibling is the base field itself, and that invalidated the concrete record's value
before ``_inverse_related`` could read it. The inverse then recomputed the old value
from the base and wrote it back.

Only a base field that names its relation explicitly carried the attributes, so the
fixture has one of each (``base_partner_ids`` implicit, ``base_tag_ids`` explicit).
Every check reads back from the database (``invalidate_all``) and from the base row.
"""
from odoo import Command
from odoo.tests.common import TransactionCase, tagged

BASE = 'test.poly.base'
CONCRETE = 'test.poly.child.a'


@tagged('post_install', '-at_install')
class TestPolyX2manyWrite(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        Partner = cls.env['res.partner']
        cls.p1 = Partner.create({'name': 'Poly x2many 1'})
        cls.p2 = Partner.create({'name': 'Poly x2many 2'})
        cls.p3 = Partner.create({'name': 'Poly x2many 3'})

    def _stored(self, record, fname):
        """The value as the database has it, seen from the concrete and the base row."""
        self.env.invalidate_all()
        concrete = record[fname]
        base = self.env[BASE].browse(record.id)[fname]
        self.assertEqual(concrete, base, "the concrete record and its base row disagree")
        return concrete

    def test_01_related_many2many_does_not_carry_the_base_relation(self):
        """The root cause, stated directly: the relation belongs to the base field."""
        field = self.env[CONCRETE]._fields['base_tag_ids']
        self.assertTrue(field.related)
        self.assertFalse(field.store)
        self.assertFalse(
            field.relation,
            "the related many2many on the concrete model claims the base's relation "
            "table, so a write through it is treated as a sibling of the base field")

    def test_02_many2many_commands_on_an_existing_record(self):
        for fname in ('base_tag_ids', 'base_partner_ids'):
            with self.subTest(field=fname):
                record = self.env[CONCRETE].create({'child_a_field': fname})

                record.write({fname: [(6, 0, [self.p1.id, self.p2.id])]})
                self.assertEqual(self._stored(record, fname), self.p1 | self.p2,
                                 "(6, 0, ids) on an existing record was dropped")

                record.write({fname: [(4, self.p3.id)]})
                self.assertEqual(self._stored(record, fname), self.p1 | self.p2 | self.p3,
                                 "(4, id) was dropped")

                record.write({fname: [(3, self.p1.id)]})
                self.assertEqual(self._stored(record, fname), self.p2 | self.p3,
                                 "(3, id) was dropped")

                record.write({fname: [Command.set([self.p1.id])]})
                self.assertEqual(self._stored(record, fname), self.p1, "Command.set was dropped")

                record.write({fname: [Command.link(self.p2.id), Command.unlink(self.p1.id)]})
                self.assertEqual(self._stored(record, fname), self.p2,
                                 "Command.link / Command.unlink were dropped")

                record[fname] = self.p3
                self.assertEqual(self._stored(record, fname), self.p3,
                                 "assigning a recordset was dropped")

                record.write({fname: [Command.clear()]})
                self.assertFalse(self._stored(record, fname), "Command.clear was dropped")

    def test_03_many2many_write_on_several_records(self):
        records = self.env[CONCRETE].create([{'child_a_field': 'a'}, {'child_a_field': 'b'}])
        records.write({'base_tag_ids': [Command.set(self.p1.ids)]})
        for record in records:
            self.assertEqual(self._stored(record, 'base_tag_ids'), self.p1)

    def test_04_one2many_commands_on_an_existing_record(self):
        Line = self.env['test.poly.base.line']
        record = self.env[CONCRETE].create({'child_a_field': 'o2m'})

        record.write({'base_line_ids': [Command.create({'name': 'L1'}),
                                        Command.create({'name': 'L2'})]})
        lines = self._stored(record, 'base_line_ids')
        self.assertEqual(sorted(lines.mapped('name')), ['L1', 'L2'], "(0, 0, vals) was dropped")
        l1 = lines.filtered(lambda line: line.name == 'L1')
        l2 = lines - l1

        record.write({'base_line_ids': [Command.update(l1.id, {'name': 'L1b'})]})
        self.assertEqual(l1.name, 'L1b', "(1, id, vals) was dropped")

        loose = Line.create({'name': 'L3'})
        record.write({'base_line_ids': [Command.link(loose.id)]})
        self.assertEqual(self._stored(record, 'base_line_ids'), l1 | l2 | loose,
                         "(4, id) was dropped")

        record.write({'base_line_ids': [Command.unlink(loose.id)]})
        self.assertEqual(self._stored(record, 'base_line_ids'), l1 | l2, "(3, id) was dropped")
        self.assertTrue(loose.exists(), "(3, id) must detach the line, not delete it")

        # Through a related one2many, (2, id) removes the line from the relation and
        # the inverse writes the remaining set on the base: the line is detached, not
        # deleted. Odoo's own `_inherits` does the same (res.users.child_ids), so that
        # is the behaviour to match, not a loss.
        record.write({'base_line_ids': [Command.delete(l2.id)]})
        self.assertEqual(self._stored(record, 'base_line_ids'), l1, "(2, id) was dropped")
        self.assertFalse(l2.base_id, "(2, id) left the line attached")

        record.write({'base_line_ids': [Command.set(loose.ids)]})
        self.assertEqual(self._stored(record, 'base_line_ids'), loose, "Command.set was dropped")
        self.assertFalse(l1.base_id, "Command.set did not detach the line left out")

        record.write({'base_line_ids': [Command.clear()]})
        self.assertFalse(self._stored(record, 'base_line_ids'), "Command.clear was dropped")
