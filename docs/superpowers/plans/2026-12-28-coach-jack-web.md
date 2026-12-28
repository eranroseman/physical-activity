# Coach Jack Web App Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ship an invite-only Convex web app where each person can talk to Coach Jack, log completed activities, review their weekly plan, and receive reminders with the browser closed.

**Architecture:** Convex owns the private, cross-device coaching record. The React app and coach call the same authenticated operations, and a browser confirmation applies an exact server-stored proposal. Convex runs reminder checks and uses Resend for email.

**Tech Stack:** TypeScript, React/Vite, npm, Convex and Convex Auth v2, Google OAuth, Convex Static Hosting, AI SDK with Kilo AI Gateway and DeepSeek V4.1 Flash, Resend, Vitest with convex-test, and Playwright.

**Spec:** [Coach Jack web app design](../specs/2026-12-28-coach-jack-web-design.md).

## Global Constraints

- The product is **Coach Jack** and the project slug is `coach-jack`. Work in this repository and adopt the new GitHub name at release.
- The first hosted release is an invite-only pilot that starts with new records.
- Resolve the account from the authenticated session on the server. Scope every record query, write, proposal and reminder to that account’s active coaching record.
- Keep active conversation text in the browser tab for the current conversation. Keep message text and record contents out of operational logs.
- Defer native apps, external MCP access, local record migration, and CSV or connected health imports.
- Develop and evaluate against fictional accounts and temporary fixtures. Apply [AGENTS.md](../../../AGENTS.md) to legacy commands and set `PHYSICAL_ACTIVITY_HOME` to a temporary directory whenever running the scripts.
- Verify Coach Jack directly against the hosted design and fictional acceptance cases. Apply [ADR 0004](../../adr/0004-shared-record-operations.md) to the shared operations and the hosted exception to [ADR 0006](../../adr/0006-private-sqlite-record.md) recorded in the spec.

## Review Focus

1. An invitation revoked while a model response is in flight blocks that response’s tool access and prevents a saved activity or displayed proposal (Task 6).
2. A timed-out form submission retried after deletion stays scoped to the retired record (Task 3).
3. An older chat response finishing after a new turn cannot restore a retired proposal (Tasks 5–6).
4. A reminder scheduled in a daylight-saving gap still has one delivery time, and a repeated clock hour produces one occurrence (Task 7).
5. A provider acceptance followed by a lost response can be replayed within the provider’s deduplication window. Retire an unresolved expired send without sending again (Task 7).

---

## File structure and shared contracts

| Files | Responsibility |
| --- | --- |
| Root `package.json`, `package-lock.json`, `index.html`, `tsconfig.json`, `vite.config.ts`, `vitest.config.ts` | One npm workspace root for the web app and backend tooling. |
| `convex/auth.ts`, `convex/auth.config.ts`, `convex/convex.config.ts`, `convex/http.ts`, `convex/pilot.ts` | Google OAuth, frontend hosting, admission and account identity. |
| `convex/schema.ts`, `convex/records.ts`, `convex/coachingFacts.ts` | Private record lifecycle, consent and persisted onboarding and check-in answers. |
| `convex/domain/calendar.ts`, `convex/domain/outcomes.ts`, `convex/activities.ts`, `convex/weekly.ts`, `convex/proposals.ts` | Calendar and outcome rules, completed activities, one weekly projection, and versioned proposals. |
| `convex/coach.ts`, `convex/coachTurns.ts`, `convex/coachGuidance.ts`, `scripts/build-coach-guidance.mjs` | Coaching tools, minimal turn metadata and guidance compiled from the repository’s Markdown. |
| `convex/crons.ts`, `convex/reminders.ts`, `convex/reminderDelivery.ts` | Due-time lookup, reservation, retry and provider acceptance. |
| `web/main.tsx`, `web/App.tsx`, `web/Coach.tsx`, `web/ThisWeek.tsx`, `web/ActivityForm.tsx`, `web/Settings.tsx` | Authenticated web shell, tab-local chat, weekly view, completed activity form and settings. |
| `convex/test.setup.ts`, `convex/*.test.ts`, `web/*.test.tsx`, `e2e/pilot.spec.ts` | Convex behavior and account tests, interface tests, and a real hosted pilot smoke. |

- `RecordId` is `Id<"records">`, `ActivityId` is `Id<"activities">`, and `PlannedId` is `Id<"plannedActivities">`.
- `LocalDate` is a validated `YYYY-MM-DD` string. `IsoWeek` is a validated `YYYY-Www` string. Use `@js-temporal/polyfill` for ISO weeks and IANA time zones. Weeks run Monday through Sunday.
- `ActivityDraft` has `type: string`, `date: LocalDate`, `minutes: number | null` and optional `start`, `intensity` and `notes`. Known minutes must be a positive integer. A null duration counts as one completed activity with missing duration.
- `PlannedDraft` has `type: string`, `intensity: string`, `minutes: number`, `date: LocalDate | null`, `schedule: string` and optional `fallback: {condition: string; type: string; minutes: number}`. A null planned date leaves the day open in its current week.
- `ActivityReceipt` has `activityId: ActivityId` and `status: "saved" | "removed"`. A `SubmissionId` identifies one logical submission. A `ConversationId` and `TurnId` identify one browser-tab conversation and one request within it.
- `WeekSummary` has `week`, `start`, `end`, `open`, `activities`, `planned`, `rescheduled`, `counts`, `totalActivities`, `knownMinutes` and `missingDurations`. A planned item includes `id`, the latest agreed fields and an `outcome` with `status` and optional `reason` and `activityId`. Counts cover `fulfilled`, `partial`, `skipped` and `unknown`.
- Use an active record ID on writes and expected record transitions. Keep a record revision for deletion previews and affected-week versions for plan proposals. Public functions resolve identity through the same admission helper.

## Tasks

### Task 1. Sign in and admit invited accounts

**Files:** Create the root app and test configuration, `convex/{auth,auth.config,convex.config,http,pilot,schema,test.setup}.ts`, `convex/pilot.test.ts`, and `web/{main,App}.tsx`. Modify `.gitignore` for `node_modules/`, `dist/`, local environment files and Playwright authentication state.

**Interfaces:** Produce `pilot.viewer(): Promise<{status: "signedOut" | "invitationRequired" | "admitted"}>`, internal `pilot.setInvite({email, enabled}): Promise<void>`, and helper `requirePilot(ctx: QueryCtx | MutationCtx): Promise<{accountId: string; verifiedEmail: string}>`. The Convex test helper `newPilot()` returns isolated `t`, `alice`, `bob` and `uninvited` callers with fictional identities.

- [ ] Create the minimal harness for React/Vite and Convex, with `npm test` running `vitest run`, `npm run typecheck` running TypeScript checks, and `npm run build` building the browser assets. Use the documented local Convex CLI for code generation. Keep the dev backend running for browser checks. [Local Convex CLI](https://docs.convex.dev/cli/agent-mode) · [Convex testing](https://docs.convex.dev/testing/convex-test)
- [ ] Add `"admits only verified invited accounts"` and `"revokes a live session’s access"` to `pilot.test.ts`. Assert `viewer.status === "signedOut"` for anonymous access, `"invitationRequired"` for verified but uninvited and unverified accounts, and `"admitted"` for an invited address with different casing. After setting Alice’s invitation to disabled, assert `await alice.query(api.pilot.viewer, {})` equals `{status: "invitationRequired"}`.
- [ ] Run `npm test -- convex/pilot.test.ts`. Expect failure before the admission operations exist.
- [ ] Implement Google OAuth using Convex Auth v2. Store the Google callback’s verified email in the server-owned user row and recover its ID with `getAuthUserId(ctx)`. Read the server-only invitation list on each protected call. Mock the Auth v2 session resolver in deterministic tests, and use real OAuth on the dev deployment in Task 8. Wire sign-in, sign-out and the invitation-required screen. Mount `/oauth/google` and the Auth routes before the Static Hosting catch-all. Set `AUTH_GOOGLE_CLIENT_ID`, `AUTH_GOOGLE_CLIENT_SECRET` and the app origin in `SITE_URL` on the deployment. The Google callback is `${CONVEX_SITE_URL}/oauth/google/callback`. [Google setup](https://docs.convex.dev/auth/convex-auth/methods/oauth#google) · [Static hosting routing](https://github.com/convex/static-hosting#app-owned-root-routing)
- [ ] Run `npm test -- convex/pilot.test.ts && npm run typecheck && npm run build`. Expect all to pass. Commit the task files as `Add Coach Jack pilot sign-in and access gate`.

### Task 2. Start and delete a private coaching record

**Files:** Extend `convex/schema.ts`. Create `convex/records.ts`, `convex/records.test.ts`, `web/Consent.tsx`, `web/Settings.tsx`, and `web/Consent.test.tsx`. Update `web/App.tsx` and `convex/test.setup.ts`.

**Interfaces:** Consume `requirePilot`. Produce `records.current(): Promise<{recordId: RecordId; timeZone: string} | null>`, `records.start({timeZone}): Promise<RecordId>`, `records.previewDeletion({recordId}): Promise<{recordId: RecordId; revision: number; counts: Record<string, number>}>`, and `records.confirmDeletion({recordId, revision}): Promise<"deleting" | "stale">`. Shared `requireActiveRecord(ctx, expectedRecordId?)` resolves the caller’s record and checks any supplied ID. Test helper `startFixtureRecord(actor, timeZone?)` defaults to `America/Chicago`.

- [ ] Add `"consent starts one private record"` and `"deletion retires the exact active record"`. Assert `current() === null` after sign-in, `new Set(await Promise.all([start(), start()])).size === 1`, and a cross-account preview or confirmation rejects. After a record write, assert `confirmDeletion(oldPreview) === "stale"`. With a fresh preview, assert the return is `"deleting"`, `current() === null`, and the next consent produces a different ID. In `"notice precedes the first save"`, assert `start` has zero calls before the privacy explanation and one call after clicking **Start my coaching record**.
- [ ] Run `npm test -- convex/records.test.ts web/Consent.test.tsx`. Expect failures for missing consent and record lifecycle operations.
- [ ] Add an account-indexed active record with a revision and confirmed time zone. Make confirmation retire its ID in the same transaction that schedules record-scoped cleanup. Purge owned rows in bounded batches, extend cleanup whenever a task adds a record-owned table, and show deletion as in progress until cleanup finishes. A replacement record requires consent and has its own ID. The privacy screen explains hosted storage, which chat text and relevant coaching facts go to Kilo AI Gateway and its inference providers, and their applicable retention. The Settings screen shows the deletion preview and refreshes stale previews.
- [ ] Run `npm test -- convex/records.test.ts web/Consent.test.tsx && npm run typecheck`. Expect all to pass. Commit the task files as `Add consent and private coaching records`.

### Task 3. Log, correct and remove completed activities

**Files:** Create `convex/domain/calendar.ts`, `convex/activities.ts`, `convex/activities.test.ts`, `web/ActivityForm.tsx`, and `web/ActivityForm.test.tsx`. Extend the schema, record cleanup and Settings or app routes where needed.

**Interfaces:** Consume `requireActiveRecord`. Produce `localDateAt(epochMs, timeZone): LocalDate`, `weekOf(date): IsoWeek`, `weekBounds(week): {start: LocalDate; end: LocalDate}`, `activities.log({recordId, submissionId, activity}): Promise<ActivityReceipt>`, `activities.correct({recordId, activityId, expectedVersion, activity}): Promise<{activityId: ActivityId; version: number}>`, and `activities.remove({recordId, activityId, expectedVersion}): Promise<ActivityReceipt>`. An internal `saveCompleted(ctx, recordId, submissionId, activity): Promise<ActivityReceipt>` provides the same transaction for chat.

- [ ] Add `"retries reuse the receipt without merging separate outings"`, `"an obsolete record cannot replay a submission"`, and `"uses today in the person's time zone"`. Assert `retryReceipt` equals `firstReceipt`, changed payload rejects with `SUBMISSION_MISMATCH`, and a second submission ID gives a different activity ID. Assert a replay after removal has `status: "removed"` and one against a retired record rejects with `STALE_RECORD`. Add assertions that `2026-02-30` is invalid, a blank duration saves as `null`, and a corrected date keeps the same activity ID. At `2026-12-21T01:30:00Z` in `America/Chicago`, assert the form date is `2026-12-20`.
- [ ] Run `npm test -- convex/activities.test.ts web/ActivityForm.test.tsx`. Expect failure before the activity functions and form exist.
- [ ] Index activities by record and actual local date, and receipts by record and submission ID. Validate and normalize the input once on the server. Save the entry and receipt together. Preserve a minimal receipt for a removed entry and purge its submitted details. Corrections keep the identifier and reject a stale item version. Increment the record revision for real writes. Clear the form and show **Activity saved** only after a receipt. Keep the submission ID on retry.
- [ ] Run `npm test -- convex/activities.test.ts web/ActivityForm.test.tsx && npm run typecheck`. Expect all to pass. Commit the task files as `Add shared completed activity operations and form`.

### Task 4. Project the weekly plan and activity totals

**Files:** Create `convex/domain/outcomes.ts`, `convex/weekly.ts`, `convex/weekly.test.ts`, `convex/weekFixtures.ts`, `web/ThisWeek.tsx`, and `web/ThisWeek.test.tsx`. Extend the schema and cleanup for weekly plans, planned activities, revisions, links and week versions.

**Interfaces:** Consume the calendar and activity contracts. Produce `assessOutcome(planned, link, completed): Outcome`, `needsFollowUp(outcome): boolean`, `weekly.get({week, asOf}): Promise<WeekSummary>` and internal `readWeek(ctx, recordId, week, asOf): Promise<WeekSummary>`. In tests, `seedWeek45(t, recordId)` seeds the existing fictional week without going through the model. Index planned activities by record plus original and effective week, and enforce unique links to either activity in the write path in Task 5.

- [ ] Add `"a week's known minutes are independent of its plan outcomes"`, `"the same planned activity moves to a new week"`, and `"an empty week shows its empty state"`. Assert initial counts `{fulfilled: 1, partial: 1, skipped: 0, unknown: 1}`, `knownMinutes === 45`, `totalActivities === 3`, and `open === true` on `2026-12-20`. Assert a compatible untimed attempt has `{status: "unknown", reason: "untimed_attempt"}` with `needsFollowUp(...) === false`, and an incompatible link has `reason: "incompatible_link"` with `needsFollowUp(...) === true`. For a Sunday-to-Monday move, assert the ID appears in `origin.rescheduled` and `destination.planned` and contributes one outcome across the two weeks. Assert the empty view renders **No activity recorded**.
- [ ] Run `npm test -- convex/weekly.test.ts web/ThisWeek.test.tsx`. Expect failure before the shared projection and screen exist.
- [ ] Implement the [progress definitions](../../progress.md) and verify them against the fictional week. Derive planned outcomes from the effective plan and links, and totals from each completed outing’s actual date. Retain original plan entries and revisions. Show the plan, outcomes, logged activities, known minutes and missing durations using the shared query. Give completed rows Edit and Remove actions using the activity operations, with confirmation for removal. Refresh the local date used by the view when the tab returns or reaches local midnight.
- [ ] Run `npm test -- convex/weekly.test.ts web/ThisWeek.test.tsx && npm run typecheck`. Expect all to pass. Commit the task files as `Show the shared Coach Jack weekly summary`.

### Task 5. Confirm exact, versioned plan proposals

**Files:** Create `convex/proposals.ts`, `convex/proposals.test.ts`, `web/ProposalCard.tsx`, and `web/ProposalCard.test.tsx`. Update `convex/{schema,activities,weekly,records}.ts`.

**Interfaces:** Consume `readWeek`, `assessOutcome` and record identity. Produce internal `proposals.offer({recordId, conversationId, turnId, reason, change}): Promise<ProposalView>` and `proposals.advanceTurn({recordId, conversationId, turnId}): Promise<void>`. Produce public `proposals.respond({recordId, proposalId, decision: "accept" | "decline"}): Promise<ProposalReceipt>`. `ProposalView` has `id`, `reason`, exact `change` and `state: "pending" | "applied" | "declined" | "stale" | "retired"`. `ProposalReceipt` has `proposalId` and `state: "applied" | "declined" | "stale" | "retired"`. Use this exact change union:

```ts
type PlanChange =
  | { kind: "createWeek"; week: IsoWeek; activities: PlannedDraft[] }
  | { kind: "addActivity"; week: IsoWeek; activity: PlannedDraft }
  | { kind: "reviseActivity"; plannedId: PlannedId; patch: Partial<PlannedDraft> }
  | { kind: "skipActivity"; plannedId: PlannedId }
  | { kind: "removePlannedActivity"; plannedId: PlannedId }
  | { kind: "linkActivity"; plannedId: PlannedId; activityId: ActivityId;
      basis: "attempt" | "fallback" | "substitution"; condition?: string };
```

- [ ] Add `"a confirmed substitution reuses the dance without double counting"`, `"only the current turn can offer a change"`, and `"only a caller's current proposal can be accepted"`. Assert `knownMinutes === 45` before and after, the existing dance ID is linked, and the new counts include `fulfilled: 2, partial: 1`. Assert an unrelated-week log still permits `state: "applied"` and a relevant edit yields `"stale"`. If a new turn commits first, assert the old approval is `"retired"` and an offer from the old turn rejects. If approval commits first, assert the change applies once and the new turn observes it. Assert a second accept equals the first receipt and Bob’s accept rejects. Assert a note correction preserves approval, a change to approved activity facts invalidates it, and removal returns the outcome to unknown.
- [ ] Run `npm test -- convex/proposals.test.ts web/ProposalCard.test.tsx`. Expect failure before these operations and the card exist.
- [ ] Store the validated change, relevant current week versions, reason and active turn when creating the offer. Check the record, current turn and affected origin, effective, destination and link weeks in the same mutation that saves an approval. One planned activity and one completed activity can each participate in only one active link. Preserve the completed entries when replacing a link or removing its planned activity. Apply a compatible unclaimed planned attempt at log time only when the person explicitly identifies it. A conflicting second outing still saves without replacing the active link. Corrections and removals bump relevant old and new week versions. Wire the card’s **Accept** and **Decline** actions to the stored proposal ID.
- [ ] Run `npm test -- convex/proposals.test.ts web/ProposalCard.test.tsx convex/weekly.test.ts convex/activities.test.ts && npm run typecheck`. Expect all to pass. Commit the task files as `Apply plan changes through confirmed proposals`.

### Task 6. Connect the browser coach to the shared record

**Files:** Create `convex/coach.ts`, `convex/coachTurns.ts`, `convex/coachingFacts.ts`, `convex/coachGuidance.ts`, `convex/coach.test.ts`, `scripts/build-coach-guidance.mjs`, `web/Coach.tsx`, and `web/Coach.test.tsx`. Update the schema, record cleanup, npm scripts and app routes.

**Interfaces:** Consume record admission, `saveCompleted`, `readWeek` and `proposals.offer/advanceTurn`. Produce `coach.sendTurn({recordId, conversationId, turnId, messages}): Promise<{text: string; receipts: ActivityReceipt[]; proposal?: ProposalView}>` as an authenticated action. `messages` contains only user and assistant text for this tab. Produce `coachTurns.receipt({recordId, conversationId, turnId}): Promise<{state: "running" | "complete" | "failed"; receipts: ActivityReceipt[]} | null>`. The internal coaching facts methods receive the server-validated active `recordId` and `turnId`. Their additional arguments are `{answers}` for `saveAnswers`, `{date, text, activityId?}` for `saveReflection`, and `{week, answers, complete}` for `saveReview`. `answers` maps the relevant known topics to text or null, with null representing a skipped topic. Read only the relevant saved facts for a turn.

- [ ] With a scripted model, add `"a lost chat response recovers the completed activity receipt"`, `"a barrier-only turn avoids activity reads"`, and `"revocation blocks an in-flight model tool call"`. Assert one completed entry per report, the same receipt from `coachTurns.receipt` on a duplicate turn ID, and zero coach activity reads or writes after revocation. Assert no weekly read for a barrier-only turn. Also test an answer plus a skipped topic in new chat context, and that an injury diagnosis request receives a clinical referral and triggers no write. After a saved untimed walk and one failed summary read, assert the successful retry has `totalActivities: 4`, `knownMinutes: 45` and `missingDurations: 1`.
- [ ] With a mocked gateway, assert the AI SDK sends `POST https://ai-gateway.kilo.ai/api/v1/chat/completions` with a fake Bearer key, the configured model ID and `parallel_tool_calls: false`. Return a tool call and verify that the follow-up request carries the corresponding tool result. Assert that the browser receives only the coach text, authorized receipts and any current proposal.
- [ ] Run `npm test -- convex/coach.test.ts web/Coach.test.tsx`. Expect failure before the authenticated coach action exists.
- [ ] Compile host-independent guidance from [coaching.md](../../coaching.md) and [progress.md](../../progress.md) into `convex/coachGuidance.ts`. Add `npm run guidance:check` to compare that generated content with its sources. Adapt the log, onboarding, plan, check-in and progress instructions to the app’s typed tools.
- [ ] In the Convex action, configure `createOpenAI` from `@ai-sdk/openai` with `baseURL: "https://ai-gateway.kilo.ai/api/v1"` and the deployment’s server-side `KILO_API_KEY`. Use AI SDK `generateText` with `kilo.chat(modelId)`, `providerOptions.openai.parallelToolCalls` set to `false`, and at most six generation steps. Default `modelId` to `deepseek/deepseek-v4.1-flash`. Allow a server-side `COACH_MODEL` override for an evaluated model update. [Kilo AI SDK setup](https://kilo.ai/docs/gateway/sdks-and-frameworks) · [Kilo model listing](https://kilo.ai/models/deepseek-deepseek-v4-1-flash)
- [ ] Reserve one active turn per conversation before calling the model. Retire unanswered proposals from previous turns. Scope every tool call again to the authorized active record and current turn. Give a batch of reported activities one save operation per turn, with a stable submission ID for each activity. Persist only turn state, proposal data and receipts. A duplicate or interrupted turn recovers those receipts before offering any new save. Show the reply and proposal card in the browser. Keep message text in tab memory and clear it on sign-out and record changes.
- [ ] Run `npm test -- convex/coach.test.ts web/Coach.test.tsx && npm run guidance:check && npm run typecheck`. Expect all to pass. Commit the task files as `Run the Coach Jack conversation in the browser`.

### Task 7. Deliver scheduled reminders

**Files:** Create `convex/crons.ts`, `convex/reminders.ts`, `convex/reminderDelivery.ts`, and `convex/reminders.test.ts`. Update the schema, record cleanup, preferences screen and mutations for activities, plans and weekly check-ins.

**Interfaces:** Consume `needsFollowUp`, private record identity and the account’s active invitation. Produce public `reminders.preferences(): Promise<ReminderPreferences>` and `reminders.update({recordId, timeZone, weekly, daily}): Promise<ReminderPreferences>`. Weekly settings have `enabled`, ISO `weekday` and local `time`. Daily settings have `enabled` and optional `fallbackTime`. Internal `reminders.postpone({recordId, turnId, occurrenceId, until}): Promise<void>` applies an explicit postponement supplied through a validated coach turn. Internal `recomputeDue(ctx, recordId, now): Promise<void>` updates the indexed next due time. Internal `reminders.dispatchDue({now}): Promise<void>` calls `sendReminder({to, occurrenceKey, appUrl}): Promise<{providerId: string}>` through `reminderDelivery.ts`.

- [ ] With a fake clock and mail provider, add `"one email covers the invitations still due"`, `"an ambiguous retry cannot duplicate a delivery"`, and `"local clock changes yield one occurrence"`. Assert zero provider calls before opt-in, one email for a coincident weekly and daily invitation, and only the weekly invitation if the daily plan was moved or completed. Assert zero after opt-out, invitation revocation or record deletion. Assert a postponement stays quiet until its new due time. For acceptance with a lost response, assert both attempts use the same key, accepted delivery count is one, and there are zero further calls once the retry window ends. In `America/Chicago`, assert a spring-forward 02:30 slot resolves to 03:30 and a fall-back 01:30 slot uses the first occurrence once.
- [ ] Run `npm test -- convex/reminders.test.ts`. Expect failure before the scheduling and delivery path exists.
- [ ] Default both email types to opt-in. Suggest Sunday at 18:00 local time for a weekly check-in. A planned activity’s explicit time takes precedence over the daily fallback time. Let the coach record a postponement with the replacement local time. Recompute the due index when preferences or eligibility change. Run a Convex cron every minute to claim due invitations in a mutation. Recheck current identity, opt-in and eligibility immediately before the internal action submits a generic message with a link to Coach Jack.
- [ ] Use the Resend send API from the internal action with the stable key for the exact recipient and body. Configure `RESEND_API_KEY` and `REMINDER_FROM` on the deployment and use `SITE_URL` for the link. Mark the covered invitations sent after provider acceptance. Keep retryable sends inside their due window and Resend’s 24-hour deduplication window. Surface a failed or uncertain terminal attempt for review after expiry. [Convex cron](https://docs.convex.dev/scheduling/cron-jobs) · [Resend idempotency](https://resend.com/docs/dashboard/emails/idempotency-keys)
- [ ] Run `npm test -- convex/reminders.test.ts convex/coach.test.ts convex/records.test.ts && npm run typecheck`. Expect all to pass. Commit the task files as `Send opt-in Coach Jack reminders`.

### Task 8. Verify the pilot and prepare the rename

**Files:** Create `e2e/pilot.spec.ts`, `playwright.config.ts`, and `docs/coach-jack-pilot.md`. Update `README.md` and the root npm scripts.

**Interfaces:** Consume the completed web app, all record and reminder interfaces, and test fixtures from Tasks 1–7. Produce `npm run verify` for deterministic tests, guidance validation, type checking and the frontend build. Produce `npm run e2e:pilot` for a hosted smoke using local, ignored authenticated session files and fictional accounts.

- [ ] Write `"the same account shares a week across independent browser sessions"` and `"a different account sees only its own week"` in the pilot smoke. Assert Alice’s two independently signed-in sessions both show the chat and form logs. Assert Bob sees only his own week. Check one successful plan confirmation and recheck the stale card after a second device changes the plan. Record the real Google login and one uninvited sign-in separately on the dev deployment. Use manually generated test sessions with Playwright storage state excluded from Git. [Playwright authentication](https://playwright.dev/docs/auth)
- [ ] Document the operator sequence for hosted assets, Google redirect URL, invitations, `KILO_API_KEY`, test sender address and time zone. Confirm the deployed model route and its retention terms for the privacy notice. On the dev deployment, use fictional data to verify that Kilo returns a tool call and the coach produces a reply after receiving its result. Run the adapted fictional 45-minute week and short coaching cases, excluding CSV and connected imports. Verify displayed answers against the tool receipts and persisted facts. Have a reviewer check empathy, autonomy and the clinical boundary. Verify one eligible email with the clients closed and redacted cloud logs.
- [ ] Run `npm run verify`. Expect the web build, durable-record tests, and guidance check to pass. Run `npm run e2e:pilot` once a dev deployment and test OAuth accounts are configured. Record any blocked checks and the corresponding setup requirement.
- [ ] Make the README the entry point for Coach Jack, with local setup and pilot verification commands. Record the GitHub repository rename to `coach-jack` and the origin update as release operations after the hosted checks pass. Commit the verification and documentation files as `Verify the Coach Jack pilot and document release`.

## Review closeout

The final whole-branch review verified the fixes for weekly note privacy, stale activity edits, prior-week editing and removal, local-day form defaults, identical-outing references, and reminder postponements after a schedule change. The implementation at `19b3900` passed 89 tests, guidance validation, type checking, the production build, and discovery of two hosted Playwright tests. A local Chromium smoke check found the invited Google sign-in control on the built app.

| Minor finding | Disposition |
| --- | --- |
| Invitation revocation only tested through the viewer | Resolved. The [record tests](../../../convex/records.test.ts) exercise revocation through an existing record query and deletion preview. |
| npm lifecycle-script warning for esbuild | Informational. A clean Linux install with Node 24 and npm 12 reproduced the warning. The locked platform binary transformed TypeScript and the app verification suite passed with the default script policy. |
| ISO year boundary | Resolved. [Calendar tests](../../../convex/activities.test.ts) cover the supported date range. [Week navigation tests](../../../web/ThisWeek.test.tsx) reach the first and last supported weeks. |
| Stale deletion preview | Resolved. The [settings test](../../../web/Settings.test.tsx) checks refreshed counts and a second explicit confirmation. |
| Stale activity editor | Resolved. The [week view test](../../../web/ThisWeek.test.tsx) checks that a draft keeps its original version until the person reopens the latest entry. |
| Identical completed outings | Resolved. Week rows and proposal cards share a stable reference, with a fallback for older rows. The [proposal tests](../../../convex/proposals.test.ts) check replacing a link between identical outings. |
| CSV and evaluation excerpts in production guidance | Resolved. The [Kilo adapter test](../../../convex/coach.test.ts) checks the actual outgoing guidance in a simulated gateway request. |
| Real Kilo coaching quality | Hosted acceptance pending. The [pilot runbook](../../coach-jack-pilot.md#check-coaching-and-delivery-on-hosted-development) requires human review of empathy, autonomy, and clinical boundaries with fictional accounts. |

The [pilot runbook](../../coach-jack-pilot.md) records the hosted checks for Google sign-in, cross-device and cross-account behavior, Kilo routing and retention, and Resend delivery. Those checks require an authorized development deployment and the fictional test setup. Production publication and the GitHub rename follow hosted acceptance.
