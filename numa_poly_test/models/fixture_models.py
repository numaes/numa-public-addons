# -*- coding: utf-8 -*-
"""
Modelos fixture para los tests de comportamiento/API de numa_poly.

Antes vivian en tests/common.py, pero los modelos definidos en tests/ se cargan demasiado
tarde y NO quedan registrados -> test_advanced_api / test_orm_behavior fallaban con
`KeyError: 'test.poly.child.a'`. Se mueven a models/ (igual que test.test1..4) para que se
registren con el modulo.
"""

from odoo import api, fields, models
from odoo.addons.numa_poly.models.poly import PolyModel


class TestPolyBehaviorA(PolyModel):
    """Simple behavior model with a Char field."""
    _name = 'test.poly.behavior.a'
    _description = 'Test Poly Behavior A'
    _depend_models = {}

    field_a = fields.Char(string='Field A')


class TestPolyBehaviorB(PolyModel):
    """Behavior model with an Integer field."""
    _name = 'test.poly.behavior.b'
    _description = 'Test Poly Behavior B'
    _depend_models = {}

    field_b = fields.Integer(string='Field B')


class TestPolyProject(PolyModel):
    """Business model injecting two behaviors (diamante: 2 _depend_models)."""
    _name = 'test.poly.project'
    _description = 'Test Poly Project'
    _depend_models = {
        'test.poly.behavior.a': 'behavior_a_id',
        'test.poly.behavior.b': 'behavior_b_id',
    }

    name = fields.Char(string='Project Name')


class TestPolyBase(PolyModel):
    """Base model for a polymorphic hierarchy."""
    _name = 'test.poly.base'
    _description = 'Test Poly Base'
    _depend_models = {}

    base_field = fields.Char(string='Base Field')
    # A base field WITH a default, so that the injected related version on the concrete
    # models can be checked not to carry it: a default belongs to the model that stores
    # the field, and writing a related field writes through to its target.
    base_defaulted = fields.Char(string='Base Field With Default', default='de-la-base')


class TestPolyChildA(PolyModel):
    """Concrete model inheriting from TestPolyBase."""
    _name = 'test.poly.child.a'
    _description = 'Test Poly Child A'
    _depend_models = {
        'test.poly.base': 'base_id',
    }

    child_a_field = fields.Char(string='Child A Field')


class TestPolyChildB(PolyModel):
    """Another concrete model inheriting from TestPolyBase."""
    _name = 'test.poly.child.b'
    _description = 'Test Poly Child B'
    _depend_models = {
        'test.poly.base': 'base_id',
    }

    child_b_field = fields.Char(string='Child B Field')


class TestPlainDelegateParent(models.Model):
    """Modelo común (no polimórfico), padre de un ``_inherits``."""
    _name = 'test.plain.delegate.parent'
    _description = 'Test Plain Delegate Parent'

    name = fields.Char(string='Name')


class TestPlainDelegateChild(models.Model):
    """Modelo común (no polimórfico) con ``_inherits`` bien declarado.

    numa_poly reemplaza el chequeo de ``_inherits`` de Odoo para todos los modelos; este fixture
    verifica que a un modelo común con el enlace declarado no le cambia nada.
    """
    _name = 'test.plain.delegate.child'
    _description = 'Test Plain Delegate Child'
    _inherits = {'test.plain.delegate.parent': 'parent_id'}

    parent_id = fields.Many2one('test.plain.delegate.parent', required=True, ondelete='cascade')
    code = fields.Char(string='Code')


class ResCountryPolyInit(models.Model):
    """Two stored fields this module adds to a table that already has rows.

    Odoo fills a NEW column on the existing rows (the default, or the compute), and it
    knows the column is new only because it is absent when `_auto_init` runs. numa_poly
    used to create such columns itself just before, with a raw ALTER TABLE, and every
    existing row stayed NULL. res.country is chosen because base loads its rows long
    before this module is installed.
    """
    _inherit = 'res.country'

    poly_test_defaulted = fields.Char(default='initialized')
    poly_test_computed = fields.Char(compute='_compute_poly_test_computed', store=True)

    @api.depends('code')
    def _compute_poly_test_computed(self):
        for country in self:
            country.poly_test_computed = 'computed-%s' % (country.code or '')
