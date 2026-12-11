# 05 — Frontend

## Language and build

- **[FE-001] MUST** TypeScript with `strict: true`, plus `noUncheckedIndexedAccess`,
  `exactOptionalPropertyTypes`, `noImplicitOverride`. guard: `fe.tsconfig-strict`
- **[FE-002] MUST NOT** use `any`. Use `unknown` and narrow. guard: ESLint
  `@typescript-eslint/no-explicit-any` (error)
- **[FE-003] MUST** The API client and its types are generated (ARC-012). Responses are
  validated at runtime at the edge (zod/valibot from the same spec).
- **[FE-004] SHOULD** React with Vite. Keep the dependency list short; every new runtime
  dependency needs a reason in the PR.

## Components that do not grow forever

Components that only grow are the frontend version of the shared-function problem.

- **[FE-CMP-001] MUST** Component limits (thresholds.toml): ≤ 150 lines per component,
  ≤ 8 props, ≤ 5 hooks, JSX depth ≤ 5. Above the limit the guard says "split", not
  "pass". guard: `fe.component-limits`
- **[FE-CMP-002] MUST NOT** add boolean props that switch layout or behaviour modes
  (`isCompact`, `variant2`, `hideHeader`). Compose instead: smaller components,
  slots/children, or a separate component. guard: `quality.flag-args` (TS rule)
- **[FE-CMP-003] MUST** Separate concerns: pages compose; feature components hold
  logic through hooks; UI components are presentational and have no data fetching.
- **[FE-CMP-004] MUST** Feature folders: `src/features/<feature>/` with its own
  components, hooks, api calls and tests. Features import each other only through
  their `index.ts`. guard: `arch.module-boundaries` (dependency-cruiser)
- **[FE-CMP-005] SHOULD** A shared UI library (`src/ui/`) holds design-system
  components only. A component moves there when a third feature needs it unchanged.

## State

- **[FE-STATE-001] MUST** Server state lives in a query cache (TanStack Query), not in
  hand-written global stores.
- **[FE-STATE-002] SHOULD** Local UI state stays local. Global client state only for
  truly global concerns (theme, session), kept tiny.
- **[FE-STATE-003] MUST** URL is the state for anything shareable (filters, tabs, ids).

## Browser security

- **[FE-SEC-001] MUST** Backend-for-frontend (BFF) pattern for user sessions: the BFF
  does the OIDC flow; the browser only holds an `HttpOnly; Secure; SameSite=Lax` (or
  `Strict`) session cookie with the `__Host-` prefix. No access or refresh tokens in
  JavaScript, `localStorage` or `sessionStorage`. guard: `security.sast`
  (semgrep: storage of tokens)
- **[FE-SEC-002] MUST** Strict Content Security Policy: nonce- or hash-based
  `script-src`, `object-src 'none'`, `base-uri 'none'`, `frame-ancestors 'none'`
  (or an allow-list), `require-trusted-types-for 'script'`. guard: `fe.headers` (checked
  against the running app in the e2e run)
- **[FE-SEC-003] MUST NOT** use `dangerouslySetInnerHTML`, `innerHTML`, `eval`,
  `new Function` or string `setTimeout`. If HTML rendering is unavoidable, sanitise with
  DOMPurify through a Trusted Types policy. guard: ESLint `react/no-danger`,
  `no-eval`, `no-implied-eval`
- **[FE-SEC-004] MUST** Security headers: HSTS with preload, `X-Content-Type-Options:
  nosniff`, `Referrer-Policy: strict-origin-when-cross-origin`, a restrictive
  `Permissions-Policy`, COOP `same-origin`.
- **[FE-SEC-005] MUST** CSRF protection for cookie-authenticated state changes:
  SameSite cookies plus a CSRF token or a custom-header check on the BFF.
- **[FE-SEC-006] MUST** The frontend is untrusted. Every check in the UI (permission,
  validation, limits) is repeated on the server. Hiding a button is UX, not security.
- **[FE-SEC-007] MUST** No third-party scripts at runtime without an ADR. Self-host
  fonts and assets. Use Subresource Integrity where an external asset is unavoidable.
- **[FE-SEC-008] MUST NOT** put secrets or internal URLs in the bundle. Everything in
  the bundle is public. guard: `security.secret-scan` on build output

## Accessibility and quality

- **[FE-A11Y-001] MUST** WCAG 2.2 AA. Automated checks with axe in component and e2e
  tests. guard: `fe.a11y` (zero serious/critical violations)
- **[FE-A11Y-002] MUST** Keyboard navigation and visible focus on every interactive
  element.
- **[FE-PERF-001] SHOULD** Performance budgets in `thresholds.toml` (JS bundle size per
  route, LCP, INP), checked in CI with Lighthouse CI. guard: `fe.budgets`

## Testing the frontend

See 09-testing. In short: test what the user sees (Testing Library queries by role
and label), not component internals. Playwright for end-to-end flows, visual
regression for key screens.
