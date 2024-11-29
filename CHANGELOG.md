# Changelog

## Security and order correctness

- Password reset now needs a signed, single-use link sent to the account's email.
- The secret key is no longer committed, and there is no default admin password.
- Prices come from the catalog, not the browser.
- Checkout makes one order per service provider in a single transaction, and takes stock.
- Only the assigned provider can accept, reject or complete an order, in that sequence.
- Cancelled and rejected orders refund the wallet once and return stock.
- Print files are private, limited by type and size, and downloaded as attachments.
- CSRF protection on every change.
- Added the missing admin users and catalog pages.
- Debug off by default; deployment no longer runs a seed script that erased the database.
- Added tests, GitHub Actions and a Dockerfile.

Databases created by earlier versions are not migrated: delete `instance/database.db`.
