# Production experience release runbook

## Local release gate

When hosted CI is unavailable, run `make release-preflight` from the repository root. It checks repository contracts, installs frozen backend/web dependencies, starts PostgreSQL/PostGIS and Valkey, applies migrations, regenerates the OpenAPI client and fails on generated drift, runs backend format/lint/type/test checks, runs web lint/type/test/build checks and executes Playwright.

A successful local preflight is evidence about the checked commit only. Record the commit SHA and environment used for the release review. Do not convert a failed check into a manual attestation without fixing the underlying failure.

## Visual QA matrix

Review the public experience at 390x844, 768x1024, 1440x900 and a wide desktop viewport. Verify the home hero, journey composer, traveller planner, stays, bookings, checkout, membership, safety and professional-host workspace. Also sample launch, production-readiness and pilot operator pages to ensure the shared workspace navigation does not hide required controls.

Keyboard through each primary page from the skip link. Confirm focus remains visible, mobile navigation opens and closes without hover, interactive cards remain usable without pointer tilt, and reduced-motion mode removes non-essential animation. Check 200% browser zoom before release.

## High-stakes screens

On checkout, verify the commercial total is loaded from the server quote, the browser does not supply the payable amount, provider checkout remains the only capture path, and server verification controls the paid state. On safety screens, maintain the visual distinction between NomadGrid support/context and external emergency authorities.

## Performance review

Use browser performance tooling on the home route and route planner. The production experience intentionally uses transform/opacity animation, SVG and CSS depth instead of mandatory WebGL. Investigate any interaction that causes sustained layout/repaint work or blocks input. Keep large decorative media optional and lazy if introduced later.

## Security review

Confirm the web response headers are present in the deployed environment. The current baseline denies framing, disables MIME sniffing, uses strict-origin-when-cross-origin referrers, limits camera/microphone/USB access and allows same-origin popups needed by provider checkout flows. Any future CSP should be introduced only after explicitly inventorying API, media, OIDC and payment-provider origins.
