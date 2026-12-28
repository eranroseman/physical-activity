# Coach Jack

Coach Jack is an invite-only web app for activity coaching. Talk with Coach Jack, log completed activities, review your weekly plan, and opt in to email reminders that arrive with the browser closed. Sign in with your invited Google account to access your private coaching record across devices.

## Local development

Use a Node.js release supported by the locked Vite version. Install dependencies and run the web verification suite from the repository root.

```sh
npm ci
npm run verify
```

Verification runs the deterministic web and Convex tests, checks generated coaching guidance, type-checks the app and smoke tests, and builds the frontend. The tests use fictional records, a mocked model gateway, and fake mail. They require no Convex account, Google session, Kilo key, or Resend key.

For interactive development, run `npx convex dev` and `npm run dev` in separate terminals. The anonymous local Convex deployment needs no access token. See the [pilot runbook](docs/coach-jack-pilot.md) for local route setup and hosted Google sign-in.

## Hosted pilot

Use the [pilot runbook](docs/coach-jack-pilot.md) to configure the development deployment and capture fictional Google sessions before running `npm run e2e:pilot`. The runbook also covers model privacy, coaching review, reminders and the release sequence.
