# NomadGrid Web

Next.js App Router application for traveller/host web experiences. Milestone 1 provides the design-system shell only; listing/search/booking workflows are not yet implemented.

```bash
pnpm --filter @nomadgrid/web dev
pnpm --filter @nomadgrid/web lint
pnpm --filter @nomadgrid/web typecheck
pnpm --filter @nomadgrid/web test
pnpm --filter @nomadgrid/web build
pnpm --filter @nomadgrid/web e2e
```

The Playwright smoke suite verifies the critical product shell and baseline keyboard/semantic accessibility without adding a copyleft accessibility dependency.
