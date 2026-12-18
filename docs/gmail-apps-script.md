# Free email through Gmail (Google Apps Script)

Render's free plan blocks SMTP, and Resend/Brevo need a domain or phone verification.
This option sends ApplyFlow's emails (verification, password reset, reminders) from a Gmail
account through a small Apps Script web app. It is free and needs no domain.
Limit: about 100 recipients a day on a personal Gmail account.

1. Open https://script.google.com while signed in to the sending Gmail account, and create a new project.
2. Replace the code with `deploy/gmail-email-script.gs`. Save.
3. Project Settings (gear) > Script Properties > Add property: `SECRET` = a long random string.
4. Run `checkSetup` once and allow the Gmail permission Google asks for.
5. Deploy > New deployment > Web app. Execute as: **Me**. Who has access: **Anyone**. Copy the `/exec` URL.
6. On the API host set:
   - `EMAIL_PROVIDER=gmail_script`
   - `EMAIL_SCRIPT_URL=<the /exec URL>`
   - `EMAIL_API_KEY=<the same SECRET>`
   - `EMAIL_FROM` is optional; its display name is used (the address is always the Gmail account).

After a code change to the script, use Deploy > Manage deployments > Edit > New version, so the URL stays the same.
