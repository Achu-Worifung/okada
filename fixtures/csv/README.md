# Shared CSV import fixtures

Read by **both** validators:

- `backend/tests/test_csv_import_agreement.py`
- `web/lib/csv/jobs.test.ts`

The console parses a dispatcher's file in the browser and shows every bad row
*before* anything is sent; the backend then refuses the whole file if any row is
bad. That is two validators for one rule, deliberately — the preview is what
makes a 200-row import a reasonable thing to confirm. But it only works if they
agree: a client that accepts what the server rejects turns the preview into a
lie, and one that rejects what the server accepts is a feature that
mysteriously does not work.

So the fixtures live here rather than twice, and each side asserts the same
verdict on the same bytes. A fixture named `good-*` must be accepted by both; a
`bad-*` must be refused by both, on the row named in `expected.json`.
