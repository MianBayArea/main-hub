MIAN V1.2 TEST BUILD — not for real employee data.
Back up mian.db before deploying. Upload app.py and requirements.txt to GitHub. Railway: set DATA_DIR to a mounted persistent volume, SECRET_KEY to a strong random secret. Set ADMIN_RESET_PASSWORD (10+ characters) and ADMIN_RESET_VERSION (unique value e.g. 1) to reset admin once per database. Remove reset password after successful login. For a new database ADMIN_PASSWORD sets initial password. Use HTTPS. Start command: gunicorn --bind 0.0.0.0:$PORT app:app (one worker).
Invitations: copy private link once, send manually; expires and is single use. No email OTP, draft saving, QR or automatic email yet. Only basic placeholder fields; edit bilingual text fields via JSON in Onboarding Settings. No exact Lark migration. Do not collect SSN or real HR data. W-4/I-9 blank PDF templates only, HR verifies externally; no official electronic signing or signed form storage. Handbook typed acknowledgment and certificate PDF upload/review. No certificate expiration reminders or training links yet. Partial Spanish translation. Database is not encrypted by this application. Existing V1.1 tables retained; production security and migration testing required.

V1.2.1 TEST ONLY
Upload all four files to GitHub. Railway custom start command: python app.py
(or gunicorn --workers 1 --bind 0.0.0.0:$PORT app:app).
New default intake fields and direct deposit choice; existing custom field settings are preserved.
Direct Deposit is a demo workflow with typed signature, fictional last four digits only, Admin review and status history. No actual bank details, SSN, DOB, ID upload, PDF authorization, email verification or live payroll integration. Do not enter real employee information. Existing W-4/I-9 remain external HR verification. Back up database before deployment. Runtime tests not performed in this environment.

V1.2.2: shared responsive layout, sidebar navigation, rounded controls, manager dashboard with live employee/punch counts. Existing routes and database retained. No new payroll security functionality. Browser/runtime testing not completed; syntax checked only. Shift Lead retains personal homepage. 

V1.3: grouped HR / Operations / Inventory / Finance navigation; Operations and Inventory are placeholders. Invitation form includes conditional inline DEMO direct deposit, required markers and server validation; creates payroll review record in same transaction. No real banking or identity data. Existing custom field settings preserved. Syntax checked only; no Flask runtime available.

V1.3.1: Warm red theme, collapsible management navigation and module overview cards. Store scope is informational; Stores is read-only. No database changes. Syntax checked; Flask/browser runtime not available.

V1.4 test: additive store registry migration, inline handbook PDF and signature history, employee bottom navigation, non-saving tax form demos. Not production tax/I-9 forms. Back up persistent database before deployment.

V1.4.1: shared select styling, employee labels and store list. Jinja sample rendering passed; Flask runtime not tested. No schema changes.

V1.5: Employee directory, profile management, invitation-linked records. Existing username remains record key. Test only; backup database. Flask runtime and browser not verified.
