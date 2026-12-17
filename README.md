V1.6 test upgrade. Replace app.py. Existing SQLite database is migrated additively. Back up first; use persistent DATA_DIR on Railway volume (photos stored in SQLite). Admin creates suppliers and grants extra store access in Operations. AI extraction is optional, manually triggered by reviewer; set OPENAI_API_KEY and DELIVERY_AI_MODEL to a supported vision model. Increase Gunicorn timeout if necessary. No API key is included. Manual item review uses JSON; no automatic unit conversion, duplicate detection, credit tracking or PDF upload yet. Only JPEG/PNG. Syntax checked, Flask runtime and API not tested. Existing onboarding remains test-only for sensitive forms.

V1.7.1: parent module links open their dashboards directly; no duplicate module heading link inside the module summary. Existing sidebar already uses parent links with feature-only children. Main Dashboard selected state and HR nested route highlighting updated. No database changes. Python syntax checked; Flask/browser runtime not tested.

V1.8.1 Hotfix: fixes duplicate stores template argument in Toast Integration, isolates Toast summary errors from main dashboard, and keeps Operations navigation expanded on Toast settings. No destructive migration. Actual production traceback unavailable; Flask runtime and live Toast tests not performed (Flask unavailable locally). Back up database before deployment. If error persists, collect Railway Deploy Logs traceback.

V1.8.2: Test Connection, Partners API discovery with manual GUID fallback, verified mapping, removal retaining history, last sync and HTTP status messages. Live API and Flask runtime not tested.

V1.8.3: Finance reports, Settings integrations, four-store migration, text fact sheets with visibility and history. Back up database before deploy. Existing duplicate old/new store names are not merged automatically. Attachments, acknowledgments, template editor and live API validation pending. Flask unavailable locally.

## V1.8.4 Employee Records
Employee directory remains at HR > Employees. Profile tabs, persistent employee ID, personal and job details, audit events, and admin-only compensation/disciplinary/performance notes. Existing onboarding, training and punch records are linked by username. Additive SQLite migration. Back up the database before deployment. Cross-store HR authorization and file attachments are not implemented; delivery access remains separate. Compensation is notes only, not payroll calculations. Python and static Jinja template parsing checked; Flask runtime unavailable in this environment.

## V1.8.5
Redesigned existing employee form. Login optional; accountless records cannot yet be activated later. Additional store access applies to delivery notes only. Hourly rate is an admin-only note. Python compilation passed; Flask runtime unavailable locally. Back up database before deployment.

## V1.8.6
Scoped Add Existing Employee layout: two columns on desktop, one on mobile, separate cards and consistent fields. No database or POST logic changes. Browser/runtime verification not performed.

## V1.8.7
Onboarding Invitations UI: labeled fields, responsive cards, explicit validity days, invitation history. No schema changes. Python compile and isolated Jinja rendering passed; full Flask/browser testing not performed.

## V1.8.8 — Invitation sharing
SMS and email open the device's messaging apps; manual sending is required. Email remains required for login. Phone is required for SMS/Both and is not stored. Copy/share available immediately after creation. Raw tokens are not retained; history supports regeneration (revokes old link, new 7-day validity), not retrieval of the original link. No database schema changes. No delivery/open tracking added. Python syntax checked; Flask and device/browser testing not performed.

## V1.9.0 TEST ONLY
Upload all files. Back up persistent DATA_DIR first. Set stable SECRET_KEY and ONBOARDING_ENCRYPTION_KEY (Fernet URL-safe base64 32-byte key, generated securely); do not rotate or lose key. Publish handbook before testing. Use fictional data only: production security review, identity verification, complete Spanish translation, certificate follow-up, payroll integration and browser tests are outstanding. Admin file review at /hr/onboarding-files. Existing deposit module remains demo; new bank data encrypted in wizard draft, not available in payroll UI. Resume password is account password. No automatic migration of revoked invitation drafts. Toast bridge preserved unchanged. Python compile only.

## V1.9.1
First invitation opens Personal Information; password created at bottom on Continue. Same session resumes draft; other sessions require password after creation. Before password creation a different session resets the unprotected draft to invitation defaults. Password excluded from autosave. Syntax checked only; Flask/browser tests unavailable. Test data only.

## V1.10.0 UI test increment
Compact onboarding fields, responsive grid, compact camera/file controls, handbook route guard correction and invalid Fernet key diagnostic. No schema changes. Dynamic builder, file previews/deletion, and full browser tests are not implemented. Retain existing encryption key. Test with dummy data only.

V1.10.1: fix CSS media query colliding with Jinja comment delimiter. No schema or key changes. Python compilation and wizard template parsing passed. Flask runtime unavailable.

V1.10.2: multi-attachment preview/delete/replace, 10 files per kind, 10 MB each, PDF/JPEG/PNG only; protected draft previews. Syntax and Jinja checked, no Flask runtime test. Back up database.

V1.11.0 partial builder: editable titles, instructions, tax/certificate lists, draft/publish and version pinning on first start. Fixed five steps; no arbitrary fields, reorder, templates or scope rules. Runtime not tested.
