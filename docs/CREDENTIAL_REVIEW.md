# Credential and upload finding review

This review covers the tracked source and candidate changes, not a certification by the Alignerr scanner. That scanner has not been rerun here.

## Reported README findings

- In the original README at commit `006ce2dbb79b2a664ec7bd45e85abd5731977205`, line 157 supplied a literal development password in a login request. It was a usable credential for the seeded fictitious accounts, so the exposure finding was valid for development authentication. It was not evidence of a production service token. The login example now JSON-encodes values from process environment variables and streams the request to curl without a credential literal or temporary JSON file.
- Original line 50 described editable Python installation, offline package caches and Windows/Linux compatibility. It contained public tool names and installation flags, with no customer information, private company material, internal system address or secret. This appears to be a false positive for sensitive material. The paragraph was simplified into an ordinary installation command and short platform notes, preserving the build-dependency and offline-cache requirements.

## Other findings and corrections

The same fixed demo password also appeared in the seed implementation and Chrome helper, and README listed it separately. The environment template supplied a fixed local database password. These literals were removed. Production configuration still has no default database credentials. Tests now generate valid passwords in memory instead of sharing a committed test password; deliberately invalid validation inputs remain test cases.

No cloud/API credential, private key, client record or private company material was identified in the tracked-source review. The identities and organizations in the seed are explicitly fictitious. A broad password-expression scan also matched minified Swagger UI label-rendering code; its context is form labels, not an assigned account password. Verified third-party assets/licenses and all migrations were retained unchanged. Ignored local `.env` settings and runtime/database folders are outside the source handoff and were preserved.

The fixes are forward commits. Older Git history still contains the former development values; history has not been rewritten. Existing development accounts also keep their current passwords until the operator deliberately rotates them. Do not describe an older checkout or an existing unrotated database as having new credentials.

## Obtain and rotate development credentials

The local operator chooses a password using README's hidden prompt and exports `ERP_DEMO_PASSWORD` into that terminal. It must contain 12–200 characters without surrounding whitespace. This variable is read only when first creating demo accounts or explicitly rotating their passwords. It is not written to repository files or printed by the seeder.

```bash
python -m erp.seed --demo
# Optional, deliberate update of existing demo accounts and session revocation:
python -m erp.seed --demo --reset-demo-passwords
```

Both commands require development mode; the existing `--demo` acknowledgement remains mandatory. A normal repeat seed is a no-op. Password rotation affects only the nine documented demo identities and their login sessions; it does not reset inventory, attendance, membership or financial data. Never run it against a production database. Browser/API examples use the same locally assigned value. Retain it in a local password manager, then unset the environment variable when finished.

## Verification

New, separately named PostgreSQL 17.9 audit databases were used. Missing-password CLI seeding failed before writing any users; first/repeat seed, explicit rotation, session revocation, login with the new value and unchanged order counts passed. The full suite passed **76 tests**, with **97% application statement coverage**. Local Chrome workflows passed with external requests blocked; attempted host-injected requests remain a browser-environment limitation for strict network checks. Ruff, formatting, compilation and Alembic schema checks were also run for the corrections. No existing development database was reset or rotated.

## Fresh source-only ZIP

After fetching the corrected main branch and confirming its commit, run from the checkout root and create an archive from the committed source rather than copying the development directory:

```bash
git archive --format=zip --output=../enterprise-erp-membership-source.zip main
```

This includes tracked source at `main` without `.git` history, ignored credentials, databases, virtual environments or browser reports. Choose a fresh output filename and verify its commit rather than reusing an older upload. Run the new archive through the external scanner to determine acceptance; these changes do not establish a scanner result.
