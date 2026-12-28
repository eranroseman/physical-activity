import { v } from "convex/values";
import { internal } from "./_generated/api";
import { env, internalAction } from "./_generated/server";

type Invitation = { to: string; occurrenceKey: string; appUrl: string };

export function message({ to, occurrenceKey, appUrl }: Invitation, from: string) {
  const body = JSON.stringify({
    to, from, subject: "A reminder from Coach Jack", text: `Open Coach Jack when you're ready: ${appUrl}`,
  });
  return { to, occurrenceKey, appUrl, body };
}

export async function sendReminder(invitation: Invitation & { body?: string }): Promise<{ providerId: string }> {
  const { occurrenceKey, body } = invitation;
  if (!env.RESEND_API_KEY || (!body && !env.REMINDER_FROM)) throw new Error("Delivery unavailable");
  const response = await fetch("https://api.resend.com/emails", {
    method: "POST",
    headers: {
      Authorization: `Bearer ${env.RESEND_API_KEY}`, "Content-Type": "application/json",
      "Idempotency-Key": occurrenceKey,
    },
    body: body ?? message(invitation, env.REMINDER_FROM!).body,
  });
  if (!response.ok) throw new Error("Delivery unavailable");
  const { id } = await response.json();
  if (typeof id !== "string" || !/^[a-zA-Z0-9_-]{1,128}$/.test(id)) throw new Error("Missing acceptance");
  return { providerId: id };
}

export const deliver = internalAction({
  args: { recordId: v.id("records"), deliveryId: v.optional(v.id("reminderDeliveries")) },
  returns: v.null(),
  handler: async (ctx, args): Promise<void> => {
    const send = await ctx.runMutation(internal.reminders.prepare, args);
    if (!send || Date.now() >= send.deadline) return;
    let receipt;
    try {
      receipt = await sendReminder(send.request);
    } catch {
      // The request may have been accepted. Only the indexed retry may replay it.
      return;
    }
    await ctx.runMutation(internal.reminders.accept, { deliveryId: send.deliveryId, ...receipt });
  },
});
