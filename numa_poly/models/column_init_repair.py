# -*- coding: utf-8 -*-
"""
Repair of the stored columns that numa_poly left uninitialized.

Until 18.0.1.2.0 the patched ``Registry.init_models`` created the missing column of
every stored field a module added to an existing table with a raw ALTER TABLE, before
Odoo's ``_auto_init`` ran. Odoo only initializes a column on the rows already there --
``_init_column`` for a default, ``add_to_compute`` for a compute or a related field --
when ``Field.update_db`` finds the column absent. Pre-created, the column stayed NULL on
every row older than the field.

What this module repairs, and only that:

* fields whose ``ir.model.data`` entry was created after numa_poly was installed and
  before the fix was deployed (both bounds read from the database / the parameter);
* stored fields with a default, a compute or a related path. Required fields are left
  alone: Odoo initialized them anyway, because the pre-created column had no NOT NULL;
* rows created before the field existed whose column is still NULL;
* for a default, or a compute the user can edit, only the rows nobody has written since
  the field existed (``write_date`` not later than the field). A NULL on a row written
  afterwards may be a value somebody cleared on purpose: it is reported, never touched;
* a default is applied only when Odoo would have applied it (``_init_column``: not for a
  value that is NULL in the column, nor for a boolean False).

``write_date``/``write_uid`` of the repaired rows are restored: the repair is not an
edit, and keeping them is what lets a second run tell the same rows apart.

The repair runs from the backfill cron (a finished registry, with every module's fields
loaded), once, when the 18.0.1.2.0 migration has left the parameter pending. It can be
run by hand in dry-run mode from a shell::

    env['ir.poly_base']._poly_column_init_repair(apply=False)

which applies everything inside a savepoint, measures, rolls back and returns the report.
"""
import logging

from odoo import fields, models
from odoo.tools import sql as sql_tools
from odoo.tools import SQL

from .poly import _poly_is_polymorphic

_logger = logging.getLogger(__name__)

# Value: 'pending <until>' (set by the 18.0.1.2.0 migration), or 'done ...' afterwards.
COLUMN_INIT_REPAIR_PARAM = 'numa_poly.column_init_repair'


class IrPolyBaseColumnInitRepair(models.Model):
    _inherit = 'ir.poly_base'

    def _cron_poly_backfill_pending(self, batch_size=500):
        Param = self.env['ir.config_parameter'].sudo()
        state = Param.get_param(COLUMN_INIT_REPAIR_PARAM) or ''
        if state.startswith('pending'):
            until = state[len('pending'):].strip() or None
            report = self._poly_column_init_repair(until=until, apply=True)
            Param.set_param(COLUMN_INIT_REPAIR_PARAM, 'done %s: %s' % (
                fields.Datetime.now(), self._poly_column_init_repair_summary(report)))
        return super()._cron_poly_backfill_pending(batch_size=batch_size)

    # ------------------------------------------------------------------ discovery

    def _poly_column_init_candidates(self, until=None, field_names=None):
        """Stored fields that numa_poly could have left uninitialized, with their dates."""
        cr = self.env.cr
        cr.execute("SELECT min(create_date) FROM ir_model_data WHERE module = 'numa_poly'")
        since = cr.fetchone()[0]
        if not since:
            return []
        cr.execute(SQL(
            """ SELECT f.model, f.name, min(d.create_date),
                       (array_agg(d.module ORDER BY d.create_date, d.id))[1]
                  FROM ir_model_fields f
                  JOIN ir_model_data d ON d.model = 'ir.model.fields' AND d.res_id = f.id
                 WHERE f.store AND f.state = 'base'
              GROUP BY f.model, f.name
                HAVING min(d.create_date) >= %(since)s
                   AND (%(until)s::timestamp IS NULL OR min(d.create_date) < %(until)s::timestamp)
              ORDER BY f.model, f.name """,
            since=since, until=until))
        result = []
        for model_name, fname, created, module in cr.fetchall():
            if model_name not in self.env:
                continue
            if field_names is not None and '%s.%s' % (model_name, fname) not in field_names:
                continue
            Model = self.env[model_name]
            field = Model._fields.get(fname)
            if (not field or not field.store or not field.column_type or field.required
                    or field.company_dependent or field.manual
                    or Model._abstract or not Model._auto or Model._transient):
                continue
            if field.compute or field.related:
                kind = 'compute'
            elif field.default is not None:
                kind = 'default'
            else:
                continue        # NULL is what Odoo would have left as well
            result.append((Model, field, created, module, kind))
        return result

    # ------------------------------------------------------------------ repair

    def _poly_column_init_repair(self, until=None, apply=False, field_names=None):
        """Find, and with ``apply`` repair, the uninitialized columns. Returns the report.

        Without ``apply`` the repair still runs, inside a savepoint that is rolled back,
        so that the report says exactly how many rows would change. ``field_names``
        ('model.field') restricts it to those fields.
        """
        candidates = self._poly_column_init_candidates(until, field_names)
        entries = {}
        with self.env.cr.savepoint() as outer:
            # A repaired field can be a dependency of another one repaired earlier in the
            # same pass (crm.lead.phone_sanitized reads phone): run passes until one sets
            # nothing. The counts of the first pass describe the database as found.
            for _pass in range(5):
                changed = 0
                for Model, field, created, module, kind in candidates:
                    name = '%s.%s' % (Model._name, field.name)
                    entry = {'field': name, 'module': module, 'kind': kind,
                             'field_created': str(created)}
                    try:
                        with self.env.cr.savepoint():
                            self._poly_column_init_repair_field(Model.sudo().with_context(
                                active_test=False, tracking_disable=True), field, created, entry)
                    except Exception as exc:   # one field must not stop the others
                        _logger.exception("[poly] column init repair failed on %s", name)
                        entry['error'] = '%s: %s' % (type(exc).__name__, exc)
                    finally:
                        self.env.invalidate_all()
                    changed += entry.get('repaired') or 0
                    if name not in entries:
                        entries[name] = entry
                    else:
                        entries[name]['repaired'] = ((entries[name].get('repaired') or 0)
                                                     + (entry.get('repaired') or 0))
                        if entry.get('error'):
                            entries[name]['error'] = entry['error']
                if not changed:
                    break
            if not apply:
                outer.close(rollback=True)
        self.env.invalidate_all()
        report = [e for e in entries.values() if e.get('null_before') or e.get('error')]
        for entry in report:
            _logger.log(
                logging.ERROR if entry.get('error') else logging.INFO,
                "[poly] column init repair%s %s (%s, %s, field created %s): NULL on %s older "
                "rows, %s eligible, %s set, %s left for review (written since)%s",
                '' if apply else ' (dry run)', entry['field'], entry['module'], entry['kind'],
                entry['field_created'], entry.get('null_before'), entry.get('eligible'),
                entry.get('repaired'), entry.get('ambiguous'),
                (', ' + entry['error']) if entry.get('error') else '')
        return report

    def _poly_column_init_repair_field(self, Model, field, created, entry):
        cr = self.env.cr
        table, column = Model._table, field.name
        columns = sql_tools.table_columns(cr, table)
        if column not in columns or 'create_date' not in columns or 'write_date' not in columns:
            entry['skipped'] = 'no column, or no create_date/write_date to tell rows apart'
            return
        cr.execute(SQL(
            "SELECT id, write_date <= %(created)s OR write_date IS NULL FROM %(table)s "
            "WHERE create_date < %(created)s AND %(column)s IS NULL ORDER BY id",
            table=SQL.identifier(table), column=SQL.identifier(column), created=created))
        rows = cr.fetchall()
        editable = kind_is_default = entry['kind'] == 'default'
        if kind_is_default and self._poly_column_init_default(Model, field) is None:
            return      # Odoo would have left these rows NULL as well (NULL, or a False boolean)
        entry['null_before'] = len(rows)
        if not rows:
            return
        if not kind_is_default:
            editable = not field.readonly or bool(field.inverse)
        eligible = [rid for rid, untouched in rows if untouched or not editable]
        if kind_is_default and field.type == 'many2one' and field.comodel_name == 'res.users':
            # "The current user" at install time was the superuser; a lead or a task
            # assigned to OdooBot now is not a repair. Reported, left for a person.
            eligible = []
        entry['eligible'] = len(eligible)
        entry['ambiguous'] = len(rows) - len(eligible)
        entry['repaired'] = 0
        if not eligible:
            return

        # The repair is not an edit: keep who and when last wrote each row -- on a
        # polymorphic model, its base rows too, which a write of the record touches.
        stamp_tables = [table]
        if _poly_is_polymorphic(Model):
            for base_name in Model._poly_chain_bases():
                base = self.env.get(base_name)
                if base is not None and base._table and base._table not in stamp_tables:
                    stamp_tables.append(base._table)
        stamps = []
        for stamp_table in stamp_tables:
            if not {'write_date', 'write_uid'} <= set(sql_tools.table_columns(cr, stamp_table)):
                continue
            cr.execute(SQL("SELECT id, write_date, write_uid FROM %(table)s "
                           "WHERE id = ANY(%(ids)s)",
                           table=SQL.identifier(stamp_table), ids=eligible))
            stamps += [(stamp_table,) + row for row in cr.fetchall()]

        records = Model.browse(eligible)
        if kind_is_default:
            # What Odoo's _init_column does, row by row so that a default meant to be
            # unique (a uuid) is not shared by every row.
            for record in records:
                value = self._poly_column_init_default(Model, field)
                if value is None:
                    continue
                cr.execute(SQL("UPDATE %(table)s SET %(column)s = %(value)s "
                               "WHERE id = %(id)s AND %(column)s IS NULL",
                               table=SQL.identifier(table), column=SQL.identifier(column),
                               value=value, id=record.id))
            self.env.invalidate_all()
            # Stored fields computed from this one were computed on NULL: recompute them.
            records.modified([column])
        else:
            self.env.add_to_compute(field, records)
        self.env.flush_all()

        for stamp_table, rid, write_date, write_uid in stamps:
            cr.execute(SQL("UPDATE %(table)s SET write_date = %(wd)s, write_uid = %(wu)s "
                           "WHERE id = %(id)s",
                           table=SQL.identifier(stamp_table), wd=write_date, wu=write_uid,
                           id=rid))
        cr.execute(SQL("SELECT count(*) FROM %(table)s WHERE id = ANY(%(ids)s) "
                       "AND %(column)s IS NOT NULL",
                       table=SQL.identifier(table), column=SQL.identifier(column), ids=eligible))
        entry['repaired'] = cr.fetchone()[0]

    def _poly_column_init_default(self, Model, field):
        """The value Odoo's ``_init_column`` would write, or None when it writes nothing."""
        value = field.default(Model)
        value = field.convert_to_write(value, Model)
        value = field.convert_to_column_insert(value, Model)
        if value is None or (field.type == 'boolean' and not value):
            return None
        return value

    def _poly_column_init_repair_summary(self, report):
        fields_set = [e for e in report if e.get('repaired')]
        return '%d field(s), %d row(s) set, %d row(s) left for review, %d error(s)' % (
            len(fields_set),
            sum(e.get('repaired') or 0 for e in report),
            sum(e.get('ambiguous') or 0 for e in report),
            sum(1 for e in report if e.get('error')))
