"""Live PostgreSQL schema and relationship introspection."""


def get_schema(cursor):
    """Read tables and columns from the active PostgreSQL schema.

    Identifiers are returned as data from ``information_schema`` rather than
    interpolated into SQL, which keeps schema discovery safe for unusual names.
    """
    cursor.execute(
        """
        SELECT table_name, column_name, data_type, udt_name
        FROM information_schema.columns
        WHERE table_schema = current_schema()
        ORDER BY table_name, ordinal_position
        """
    )

    schema = {}
    for table_name, column_name, data_type, udt_name in cursor.fetchall():
        schema.setdefault(table_name, []).append(
            {"name": column_name, "type": data_type or udt_name}
        )
    return schema


def get_foreign_keys(cursor, db_name):
    """
    Return a nested dict of foreign-key relationships:
        { table_name: { referenced_table: [{ "column": fk_col,
          "referenced_column": pk_col }] } }
    """
    # ``db_name`` is retained for the old public function signature.  In
    # PostgreSQL relationships are scoped to a schema, not a database name.
    cursor.execute(
        """
        SELECT
            child.relname AS table_name,
            child_column.attname AS column_name,
            parent.relname AS referenced_table_name,
            parent_column.attname AS referenced_column_name
        FROM pg_catalog.pg_constraint AS fk
        JOIN pg_catalog.pg_class AS child
          ON child.oid = fk.conrelid
        JOIN pg_catalog.pg_class AS parent
          ON parent.oid = fk.confrelid
        JOIN pg_catalog.pg_namespace AS child_schema
          ON child_schema.oid = child.relnamespace
         AND child_schema.nspname = current_schema()
        CROSS JOIN LATERAL unnest(fk.conkey, fk.confkey) WITH ORDINALITY
          AS key_columns(child_attnum, parent_attnum, position)
        JOIN pg_catalog.pg_attribute AS child_column
          ON child_column.attrelid = child.oid
         AND child_column.attnum = key_columns.child_attnum
        JOIN pg_catalog.pg_attribute AS parent_column
          ON parent_column.attrelid = parent.oid
         AND parent_column.attnum = key_columns.parent_attnum
        WHERE fk.contype = 'f'
        ORDER BY child.relname, key_columns.position
        """
    )

    fks = {}
    for table_name, column_name, ref_table, ref_col in cursor.fetchall():
        # Use a list-of-dicts so multiple FKs to the same table are preserved.
        # e.g. film.language_id AND film.original_language_id both → language
        fks.setdefault(table_name, {}).setdefault(ref_table, []).append({
            "column":            column_name,
            "referenced_column": ref_col,
        })
    return fks
