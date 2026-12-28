# Coach Jack web app

## Intent

Bring the Physical Activity plugin’s coaching experience to a multi-user web app on Convex. Each person signs in to a private coaching record they can use across devices. They can talk to the coach, log a completed activity directly, review their weekly plan, and receive reminders with the browser closed.

The product is **Coach Jack** and the project slug is `coach-jack`. There are no existing users. The first hosted release is an invite-only pilot that starts with new records.

## Approaches

| Approach | Trade-off |
| --- | --- |
| **Browser coach with a small activity view** | Carries the coaching experience into the first release. It requires a chat tool boundary, a way to confirm proposals, and conversation evaluations alongside the record tests. |
| Activity record first | A form, weekly view and reminders can ship sooner. Conversational onboarding, plan discussion and weekly check-ins would follow in a later release. |

The user chose the browser coach with a small activity view. Use the same coaching record operations for chat and the form so a person can switch between them and see the same facts.

## First release

```text
Coach Jack
Coach        This week        Settings

Coach        Talk to the coach
This week    Weekly plan · Completed activities · Log an activity
Settings     Time zone · Reminder preferences · Delete coaching record
```

- Sign in with an invited Google account. Explain hosted storage and model processing before the person agrees to start their coaching record. A person who wants to log right away can do so after consent. Onboarding can resume later from confirmed answers and skipped topics.
- In Coach, use the existing [coaching method](../../coaching.md) and relevant skill guidance. A quick log ends with a save receipt. A person who wants to talk about a barrier can do so with their activity history closed. During a weekly check-in, the coach asks what helped and what got in the way.
- Log an activity with a form that accepts an activity type, local date and optional duration. Default the date to today in the person’s time zone. Chat and the form use the same validation, save operation and receipt. Retrying the same submission returns its receipt. Two separately submitted walks can share identical details.
- In This week, show the latest agreed plan, completed activities, each planned activity’s outcome, known minutes and the count of activities with no recorded duration. The coach reads the same summary. Fallbacks, partial completions, accepted substitutions and unknown outcomes follow the existing [progress definitions](../../progress.md). The person can correct or remove their own entries.
- Show proposals in Coach with the specific change and its reason. The person accepts or declines through the proposal in the app. A new message in that conversation retires the unanswered proposal before the coach processes the message. The coach can offer a fresh proposal after clarifying.

Defer native apps, external MCP access, local record migration, and CSV or connected health imports. The first release uses individual accounts and private records. Team and human-coach sharing can be designed separately if needed.

## Account and record boundaries

Use a React/Vite app and a TypeScript Convex backend. The proposed defaults are Convex Auth v2 with Google sign-in, Convex Static Hosting, and Resend for reminder email. The implementation plan selects one tool-capable model and configures its version on the server. Use a server-side action to call it and pass only the conversation and record facts needed for the turn. [Convex Auth](https://docs.convex.dev/auth/convex-auth) · [Convex hosting](https://www.convex.dev/components/static-hosting) · [Convex actions](https://docs.convex.dev/functions/actions) · [Resend integration](https://www.convex.dev/components/resend)

Start with a server-side list of invited email addresses that the operator manages. Match the verified Google address against that list before admitting the person. Show a brief invitation-required message to an uninvited person and deny access to the coaching record and tools. Removing an invitation revokes app access and suppresses future reminders. Use the authenticated account ID for record ownership and the invited address for pilot admission.

Resolve the account from the authenticated session on the server. Scope every record query, write, proposal and reminder to that account’s active coaching record. Derive ownership on the server, including for chat tools and background jobs. Reject identifiers belonging to another account even when the caller knows them. The record has its own identity so that deleting it and starting again invalidates old approvals and queued jobs.

Store activity entries, weekly plans and confirmed changes, activity links, confirmed profile answers, self-reflections and review answers, and reminder preferences. Keep active conversation text in the browser tab for the current conversation. Returning on another device starts a new chat with access to the person’s saved coaching facts. Explain that the model provider processes the turn, including record facts supplied to the model. Keep message text and record contents out of operational logs.

The browser’s authenticated confirmation action applies the exact server-stored proposal. Inside the write, check the active record, proposal state and the versions of all affected weeks. Closing a proposal, applying it, or replacing a link is atomic with the corresponding record update. A stale proposal offers a fresh review with the current facts. For deletion, show the scope and require a separate confirmation that is checked against the same record preview. Explain any configured backup and provider retention in the privacy notice.

This design supersedes [ADR 0006](../../adr/0006-private-sqlite-record.md) for the hosted app. The legacy plugin is a reference for behavior during the port. [ADR 0004](../../adr/0004-shared-record-operations.md) still supplies the shared-operation principle. At release, adopt `coach-jack` for the project and GitHub repository. Historical plugin instructions retain the original command names where they describe the old host and its records.

## Reminders

Offer opt-in email for weekly check-ins and planned activities. Let the person choose the schedule and confirm their time zone. Send to the verified address for the signed-in account. Use a generic message with a link to Coach Jack.

A Convex scheduled function finds reminders that are due and checks the current plan, outcomes, postponements and preferences before reserving them. It combines coincident invitations and rechecks eligibility immediately before sending. Mark the covered invitations sent after the email provider accepts them. Use a stable delivery key for the same email across retries, and stop automatic retries before the provider’s deduplication window expires. An activity move, completion, opt-out or deleted record invalidates a reminder before it is sent. A weekly invitation remains eligible when a coincident activity invitation is suppressed. Adapt the existing delivery rules to run on the server. [Delivery rules](../../../marketplace/plugins/physical-activity/references/reminders.md#check-at-delivery-or-in-conversation) · [Resend deduplication](https://resend.com/docs/dashboard/emails/idempotency-keys)

## Acceptance

- Sign in with an invited fictional account and start a record after consenting. Verify that an uninvited account gets the invitation-required message, cannot create a coaching record and cannot trigger a model call. Verify that revoking an invitation blocks existing sessions from using coaching operations and suppresses future reminders.
- Sign in to one fictional account from two sessions and see a chat log and a form log appear in the same weekly view. Retry a timed-out submission and verify it saves once.
- Sign in as a second account and verify that direct calls, chat tools, proposal approvals and scheduled deliveries cannot expose or change the first account’s record. Verify that deleting and recreating a record disables stale proposals and jobs.
- Adapt the [45-minute week](../../evals.md#the-45-minute-week) through the fallback, partial completion, unknown Friday and accepted substitution, using the same dance entry. Verify that the total stays at 45 known minutes. A later untimed walk adds an activity and a missing duration. Retry a failed summary independently of the save.
- Exercise the [coaching cases](../../evals.md#short-cases) that cover privacy before saving, resumable onboarding, a pure barrier conversation, a corrected premise, a cross-device plan conflict and an injury question. Judge the visible reply against the tool receipts and saved facts.
- With clients closed, verify that eligible reminders arrive, coincident reminders combine and a failed send retries without a second delivery after provider acceptance. Verify suppression after a move, completion, opt-out and record deletion, and verify scheduling in the person’s time zone across a daylight-saving transition.

Develop and evaluate against fictional accounts and temporary fixtures. Choose the layout details, module boundaries, provider settings and rollout sequence in the implementation plan. Review this design before scaffolding or deploying the app.
