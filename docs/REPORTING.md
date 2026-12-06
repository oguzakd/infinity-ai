# Reporting

Reporting calculations use authorized SQLAlchemy rows and `Decimal` totals. Date boundaries use the requested calendar range with Europe/Istanbul conversions. The output distinguishes order totals, invoice recorded totals, paid invoices, overdue recorded invoice values, and open opportunity estimates; it does not infer the remaining balance on partial invoices.

`reporting_*` tools provide summaries, comparisons, representative/customer summaries, daily briefing, and actual PDF/XLSX generation. `/api/v1/reports` creates, lists, and describes artifacts. `/api/v1/reports/{id}/download` requires an authenticated user with report permission and artifact ownership. Files live under `REPORT_STORAGE_PATH` (default `backend/.private_reports`), outside static paths. UUID references are path-checked; `.private_reports/` is git-ignored.

PDFs embed the bundled Roboto font (Apache-2.0 font license) for Turkish characters, branded title/date range, executive summary, KPI/sales tables, chart, source/simulation note, and page numbers. XLSX files include formatted `Özet`, `Sipariş Detayı`, `Fatura Detayı`, and `Açık Fırsatlar` sheets with typed numeric values, formulas, filters, and frozen headers.

The mail builder can prepare a simulated email reply with an owned report attachment. The executive-only simulated WhatsApp document action uses the same report owner/scope and 10 MB size checks. Both require action approval; persistence records attachment metadata, never external delivery.

Verified on 2 Dec 2026: Groq selected PDF and Excel tools in a single Kasım 2026 request. A 17,223-byte two-page PDF and 8,398-byte XLSX were readable/valid, and both authenticated downloads returned 200. Example ignored local files:

- `backend/.private_reports/4e873a2c-51cb-44eb-b88e-977271175083.pdf`
- `backend/.private_reports/38bf870f-00c4-4a6b-beec-30fcf3e18f31.xlsx`

The Flutter report screen lists owned artifacts, creates the current month's PDF or Excel report, downloads bytes through the authenticated API, and opens the platform save dialog. macOS deployment target is 10.15.4 to satisfy the file-save package minimum.
