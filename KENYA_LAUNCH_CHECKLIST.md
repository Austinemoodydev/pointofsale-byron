# DukaOS Kenya launch gate

The application code is suitable for a controlled production pilot after every item below is completed. Items involving regulators or provider credentials cannot be completed in source code alone.

## Mandatory before accepting live customers

- Deploy with `config.settings_production`, HTTPS, explicit hosts/origins, a unique encryption key, SMTP, MySQL and Redis.
- Store secrets in the deployment secret manager, never in the repository or container image.
- Run the complete release gate in `PRODUCTION.md` against the exact release image.
- Copy encrypted backups off-host and complete a documented database-and-media restore drill.
- Configure monitoring and alerts for API errors, queue failures, database/disk capacity, M-PESA callbacks, eTIMS failures and backup age.
- Register the operating entity with the ODPC as controller and/or processor when required; maintain privacy, retention, breach-response and data-processing procedures.
- Complete KRA eTIMS onboarding and OSCU/VSCU sandbox testing/certification before enabling production eTIMS. A mocked API test is not KRA certification.
- Use production Daraja credentials and a public HTTPS callback; complete Safaricom merchant testing and reconciliation before live M-PESA acceptance.
- Use only authorised PSP/acquirer integrations. Obtain legal advice before operating as a payment service provider or holding/transmitting customer funds.
- Replace placeholder legal entity, support, privacy-contact and retention details in customer-facing documents.

## Pilot acceptance tests

- Run at least one complete business day with real devices: open shift, barcode sales, cash/M-PESA/card, return, close shift and reconciliation.
- Test loss of internet, API restart, worker restart, duplicate callbacks and recovery of a paid draft.
- Test owner, manager, cashier, accountant and stock-keeper permissions with separate accounts.
- Reconcile stock, cash drawer, bank clearing, customer debt, journals and eTIMS records against the pilot transactions.
- Test supported 58 mm/80 mm printers, barcode scanners, phones/tablets and the browsers named in the support policy.
- Record recovery time and recovery point results from a full restore drill.

## Commercial readiness

- Define pricing, onboarding, support hours, incident severity targets and service-level commitments.
- Prepare customer onboarding, cashier training and manager reconciliation guides.
- Establish a support channel and escalation rota for payment, eTIMS and data incidents.
- Obtain Kenyan legal/tax review of contracts, privacy notices, payroll assumptions and accounting defaults.

Do not market the product as KRA-certified, CBK-authorised or PCI-certified unless the relevant organisation has formally granted that status.
