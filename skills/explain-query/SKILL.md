---
name: explain-query
description: Analyze the PostgreSQL execution plan of a Django view, a queryset or a SQL query - get the real SQL, run EXPLAIN (through the dbhub MCP if the project has it), find the bottlenecks and propose ORM or index changes. Read-only. Use when the user types /explain-query, asks for the execution plan of a query, or through /kickoff and /flow once the implementation is done.
argument-hint: "<view | queryset | SQL | file:line>"
---

# /explain-query

From a view, queryset or SQL query to a diagnosis backed by the real plan.

## Ground rules

- **`ANALYZE` executes the query.** Use it only on a pure read. For `INSERT`, `UPDATE`, `DELETE`, `MERGE`, a CTE that writes, `SELECT ... FOR UPDATE` or a function that may write, run plain `EXPLAIN`, without `ANALYZE`.
- **Know which database you are on before running anything.** If there are several connections, or it looks like production or you can't tell, ask the user which one to use and whether `ANALYZE` is allowed there.
- Never run DDL or create indexes to test, and never loosen dbhub's read-only mode or limits.
- Don't modify code: propose, and apply only what the user picks.
- Never invent a plan. If nothing could be run, say so and label the analysis as static.

## 1. Get the real SQL

`$ARGUMENTS` is a view, a queryset, SQL or a `file:line`. If it is empty, take the query being discussed; if there is none, ask.

- **SQL** → use it as is. If it has parameters, ask for representative values or take them from the database: the plan depends on them.
- **Queryset** → compile it with the project's `manage.py shell`, without evaluating it:

  ```python
  from django.db import connection
  print(connection.ops.compose_sql(*qs.query.sql_with_params()))  # Django 4.2+
  ```

  On older versions use `cursor.mogrify(sql, params)`. `str(qs.query)` is only good for reading: it doesn't quote the parameters, so it may not be valid SQL. With several databases, use `connections[qs.db]`.
- **View** → read `get_queryset`, filters, pagination and serializer. Then, on a local database only and only for `GET`, call it with the test client inside `CaptureQueriesContext(connection)` to get every query with its values. Count the queries and group the ones that differ only in their parameters: **that is where N+1 shows up, not in an `EXPLAIN`**. If it can't be run, look for N+1 by reading the serializer and say it is not measured. Continue with the slowest or most repeated queries.

`sqlmigrate` prints the SQL of a migration, not of a query: use it only if the user asks about a migration, and don't `EXPLAIN` its DDL.

## 2. Run the plan

1. Plain `EXPLAIN` first. If the estimated cost suggests it could take minutes, ask before going on.
2. If it is a pure read, `EXPLAIN (ANALYZE, BUFFERS) <query>`.

Where to run it, in this order:

- **`dbhub` MCP**, if the project has it: its SQL execution tool, on the connection that matches the environment. Use its schema search for the existing indexes. If it rejects `ANALYZE`, stay with the plain `EXPLAIN` and say so.
- **Django**, if there is no dbhub: `qs.explain(analyze=True, buffers=True)` from `manage.py shell`, after checking the host in `settings.DATABASES`.
- **Neither** → give the user the `EXPLAIN` in a parameterized `.sql` file to run, and wait for the output.

## 3. Read it

Start with the node that takes the most own time (`actual time` × `loops`, minus its children), not the first one that looks bad.

- **Seq Scan**: a problem only if it reads many rows and discards most of them (`Rows Removed by Filter`). On a small table, or when most of the table is returned, it is the right plan.
- **Estimated vs actual rows** off by 10× or more: outdated statistics (`ANALYZE <table>`) or correlated columns.
- **Nested Loop** with many `loops`: missing index on the inner side, or a bad estimate.
- **Memory**: `Sort Method: external merge`, `Hash` with `Batches` > 1 or `temp read/written` mean it spilled to disk.
- **Buffers**: a high `shared read` is disk; many buffers for few rows is wasted reading.
- **Index Scan** that still filters many rows: the index doesn't cover the condition, or its column order is wrong.
- Large `OFFSET`, functions over an indexed column, `LIKE '%x%'` and joins that multiply rows before a `DISTINCT`.

A local database with little data gives a different plan than production. If the tables are small, say so and don't conclude from the times.

## 4. Propose

Check first that the index doesn't already exist, in the models and in the database. Fewest changes that attack the measured bottleneck:

- **ORM**: `select_related` (FK, one-to-one), `prefetch_related` / `Prefetch` (many), `only` / `defer` / `values` when wide rows are the cost (`only` causes N+1 if a deferred field is read), `Exists` instead of join + `distinct`, keyset pagination.
- **Index**: in `Meta.indexes`, with equality columns before range ones; partial (`condition=`) or covering (`include=`) if the plan justifies it. On tables with data, the migration uses `AddIndexConcurrently` with `atomic = False`. Mention its cost on writes.

An index is a hypothesis until it is measured: say which node of the plan it should change.

## 5. Report

In Spanish:

1. **Consulta**: the SQL, the database it ran on, and whether it used `ANALYZE`.
2. **Diagnóstico**: one or two sentences with the main bottleneck and the total time.
3. Findings, by impact:

   | # | Impacto | Nodo o consulta | Evidencia del plan | Mejora propuesta |
   |---|---|---|---|---|

4. **Cambios**: snippet of each proposal, with `file:line`.

If the query is fine, say so and propose nothing. Otherwise ask which ones to apply (e.g. "¿aplico 1 y 2?"). After applying a change to the ORM, repeat the plan and show before and after.
