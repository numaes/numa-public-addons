# -*- coding: utf-8 -*-
"""Two numa_poly defects, pinned on this module's own fixtures.

Both are already covered in `numa_poly/tests`, but only on models of other modules
(`conversation.message.twilio`, `project.task` with numa_planning_project), so those
tests skip on a database without them. These run wherever numa_poly_test is installed.
The third defect of the same batch, an unknown create key dropped in silence, is in
`test_unknown_field_not_dropped`.
"""
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestInjectedRelatedCarriesNoDefault(TransactionCase):
    """A default belongs to the model that STORES the field.

    numa_poly injects the base's fields into the concrete model as non-stored related
    ones. Odoo merges the attributes of same-named fields along the MRO, so a field
    that says nothing about `default` inherits the base model's and comes out `related`
    AND defaulted. Odoo applies a default on create, and writing a related field writes
    THROUGH to its target, so creating a concrete record against an EXISTING base row
    overwrote a value that row already held. (Every inbound Twilio message was stored as
    outgoing.)

    Creating a concrete record over an EXISTING base row, the case where the value was
    lost, is covered on the Twilio model by `numa_poly/tests/test_poly_selection_not_silent`.
    Doing it on these fixtures makes numa_poly log that the base row belongs to
    `test.poly.base`, so it is not repeated here.
    """

    def test_01_the_injected_related_has_no_default(self):
        field = self.env['test.poly.child.a']._fields['base_defaulted']
        self.assertTrue(field.related, "this test is about an injected related field")
        self.assertFalse(field.store)
        self.assertFalse(
            field.default,
            "a non-stored related field must not carry the base field's default")

    def test_02_the_default_still_applies_where_the_value_lives(self):
        base = self.env['test.poly.base'].create({'base_field': 'b'})
        self.assertEqual(base.base_defaulted, 'from-the-base',
                         "the base model keeps its own default")

    def test_03_the_default_still_applies_to_a_new_concrete_record(self):
        """Without the default on the related field, a fresh concrete record must still
        get the base's default: the base row is created with it."""
        child = self.env['test.poly.child.a'].create({'child_a_field': 'child'})
        self.assertEqual(child.base_defaulted, 'from-the-base')


@tagged('post_install', '-at_install')
class TestNativeMeansDeclared(TransactionCase):
    """"Native" must mean "a module declared it here", not "the class carries it".

    `_poly_native_field_names` decides which fields poly must NOT replace with a
    related-to-base version. It scanned `cls.mro()`, which also contains the registry's
    aggregate class -- and that class carries EVERY field of the model, including the
    ones poly itself injected. So "native" came to mean "any field at all".

    The answer is cached, and the cache is filled during registry setup, when the
    aggregate class is not yet populated -- so it depended on WHEN it was asked rather
    than on what the model declares. These tests clear the cache and ask again.
    """

    def _native_recomputed(self):
        from odoo.addons.numa_poly.models.poly import _POLY_NATIVE_FNAMES
        cls = type(self.env['test.poly.child.a'])
        _POLY_NATIVE_FNAMES.pop(cls._name, None)
        try:
            return set(cls._poly_native_field_names())
        finally:
            _POLY_NATIVE_FNAMES.pop(cls._name, None)

    def test_01_what_the_model_declares_is_native(self):
        self.assertIn('child_a_field', self._native_recomputed())

    def test_02_a_field_of_the_base_is_not_native_even_if_the_class_carries_it(self):
        native = self._native_recomputed()
        self.assertNotIn(
            'base_field', native,
            "a field the base declares is not this model's own, whatever the aggregate "
            "class happens to carry when the question is asked")
        self.assertNotIn('base_defaulted', native)

    def test_03_the_answer_does_not_depend_on_when_it_is_asked(self):
        self.assertEqual(self._native_recomputed(), self._native_recomputed())
