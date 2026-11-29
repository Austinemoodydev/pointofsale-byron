# DukaOS production runbook

1. Copy `.env.production.example` to `.env.production` and replace every placeholder.
2. Put the API and frontend behind an HTTPS reverse proxy. Never expose MySQL or Redis publicly.
3. Run `docker compose --env-file .env.production -f docker-compose.production.yml up -d --build`.
4. Confirm `/health/live/` and `/health/ready/` return HTTP 200.
5. Create the first owner with `docker compose -f docker-compose.production.yml exec api python manage.py createsuperuser`.
6. Configure and test SMTP, Daraja production credentials/callback URL, eTIMS credentials, report delivery, and object/media storage.
7. The `backup` container creates encrypted daily MySQL and media backups in the `backup_data` volume. Copy backups off-host, apply restricted access, and verify one with `docker compose --env-file .env.production -f docker-compose.production.yml exec backup /app/ops/verify-backup.sh /backups/<timestamp>` before accepting live transactions.
8. Run one supervised POS close, stock reconciliation, accounting close, and payroll in parallel with existing records.
9. Monitor API 5xx errors, Celery failures, database capacity, disk use, callback failures, and backup age.

Backups stored only on the application host are not disaster recovery. Replicate the encrypted files to a separate region/provider and perform a full database-and-media restore drill at least quarterly.

## Release gate

Run before every deployment:

```bash
python manage.py check --deploy --settings=config.settings_production
python manage.py makemigrations --check --dry-run
python manage.py test --noinput
cd frontend && npm ci && npm run typecheck && npm run build
```

Do not deploy when any command fails. Database migrations and backups must be completed before switching traffic.
