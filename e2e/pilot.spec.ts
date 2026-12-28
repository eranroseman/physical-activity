import { constants } from "node:fs";
import { access } from "node:fs/promises";
import { randomUUID } from "node:crypto";
import { expect, test, type Browser, type Page } from "@playwright/test";

const statePaths = {
  alice1: "playwright/.auth/alice-1.json",
  alice2: "playwright/.auth/alice-2.json",
  aliceIsolation: "playwright/.auth/alice-isolation.json",
  bob: "playwright/.auth/bob.json",
};
const setup = "See docs/coach-jack-pilot.md for hosted dev setup and Google session capture.";
let pilotUrl: URL;

test.beforeAll(async () => {
  const url = process.env.PILOT_BASE_URL;
  if (!url) throw new Error(`Set PILOT_BASE_URL to the hosted development app URL. ${setup}`);
  pilotUrl = new URL(url);
  if (pilotUrl.protocol !== "https:") throw new Error(`PILOT_BASE_URL must use HTTPS. ${setup}`);
});

async function requireStates(...states: (keyof typeof statePaths)[]) {
  for (const state of states) {
    const path = statePaths[state];
    await access(path, constants.R_OK).catch(() => {
      throw new Error(`Missing or unreadable session file ${path}. ${setup}`);
    });
  }
}

async function openPilot(browser: Browser, state: keyof typeof statePaths) {
  const page = await browser.newPage({ storageState: statePaths[state] });
  await page.goto(pilotUrl.href);
  const start = page.getByRole("button", { name: "Start my coaching record" });
  const coach = page.getByRole("heading", { name: "Talk to Coach Jack" });
  await expect(start.or(coach), `Session ${state} must be signed in and invited. ${setup}`).toBeVisible();
  if (await start.isVisible()) {
    await page.getByLabel("Confirm your time zone").fill("America/Chicago");
    await start.click();
  }
  await expect(coach).toBeVisible();
  return page;
}

async function openWeek(page: Page) {
  await page.getByRole("button", { name: "This week", exact: true }).click();
  const week = page.getByRole("region", { name: "This week" });
  await expect(week.getByRole("heading", { name: "Completed activities" })).toBeVisible();
  return week;
}

async function logFromForm(page: Page, type: string, minutes: string) {
  await openWeek(page);
  const form = page.getByRole("region", { name: "Log completed activity" });
  await form.getByLabel("Activity type").fill(type);
  await form.getByLabel("Minutes (optional)").fill(minutes);
  const date = await form.getByLabel("Date", { exact: true }).inputValue();
  await form.getByRole("button", { name: "Save activity" }).click();
  await expect(form.getByRole("status")).toHaveText("Activity saved");
  return date;
}

async function send(page: Page, message: string) {
  await page.getByRole("button", { name: "Coach", exact: true }).click();
  const replies = page.getByRole("log").getByText("Coach Jack", { exact: true });
  const previous = await replies.count();
  await page.getByRole("textbox", { name: "Message" }).fill(message);
  await page.getByRole("button", { name: "Send", exact: true }).click();
  await expect(replies).toHaveCount(previous + 1);
}

async function proposal(page: Page, message: string, activity: string, minutes: number) {
  await send(page, message);
  const card = page.getByRole("article", { name: "Proposed plan change" });
  await expect(card).toContainText(activity);
  await expect(card).toContainText(`${minutes} min`);
  return card;
}

test.describe("Shared week", () => {
  test.beforeAll(() => requireStates("alice1", "alice2"));

  test("the same account shares a week across independent browser sessions", async ({ browser }) => {
    const alice1 = await openPilot(browser, "alice1");
    const alice2 = await openPilot(browser, "alice2");
    const marker = randomUUID().slice(0, 8);
    const chatActivity = `fictional Alice walk ${marker}`;
    const formActivity = `fictional Alice cycle ${marker}`;
    const date = await logFromForm(alice2, formActivity, "20");
    await send(alice1, `For this fictional pilot, log my completed activity with the exact type "${chatActivity}" on ${date} for 25 minutes.`);
    await expect(alice1.getByRole("log").getByText("Activity saved.", { exact: true })).toBeVisible();
    for (const page of [alice1, alice2]) {
      const week = await openWeek(page);
      await expect(week.getByRole("listitem").filter({ hasText: `${date} · ${chatActivity} · 25 min` })).toHaveCount(1);
      await expect(week.getByRole("listitem").filter({ hasText: `${date} · ${formActivity} · 20 min` })).toHaveCount(1);
    }

    const oldActivity = `fictional Alice swim ${marker}`;
    const newActivity = `fictional Alice dance ${marker}`;
    const createPlan = (activity: string, minutes: number) =>
      `For this fictional pilot, propose a new plan for the ISO week containing ${date}. It has exactly one item, "${activity}", on ${date} for ${minutes} minutes, light intensity, flexible time. Show the confirmation card.`;
    const stale = await proposal(alice1, createPlan(oldActivity, 12), oldActivity, 12);
    const current = await proposal(alice2, createPlan(newActivity, 18), newActivity, 18);
    await current.getByRole("button", { name: "Accept", exact: true }).click();
    await expect(current.getByRole("status")).toHaveText("Plan updated.");
    await stale.getByRole("button", { name: "Accept", exact: true }).click();
    await expect(stale.getByRole("status")).toHaveText("The facts changed. Ask Coach Jack for a fresh review.");
    const updated = await openWeek(alice1);
    await expect(updated.getByRole("listitem").filter({ hasText: `${newActivity} · 18 min` })).toHaveCount(1);
    await expect(updated.getByRole("listitem").filter({ hasText: oldActivity })).toHaveCount(0);
  });
});

test.describe("Account isolation", () => {
  test.beforeAll(() => requireStates("aliceIsolation", "bob"));

  test("a different account sees only its own week", async ({ browser }) => {
    const alice = await openPilot(browser, "aliceIsolation");
    const bob = await openPilot(browser, "bob");
    const marker = randomUUID().slice(0, 8);
    const aliceActivity = `fictional Alice row ${marker}`;
    const bobActivity = `fictional Bob swim ${marker}`;
    const aliceDate = await logFromForm(alice, aliceActivity, "14");
    const bobDate = await logFromForm(bob, bobActivity, "16");
    const bobWeek = await openWeek(bob);
    await expect(bobWeek.getByRole("listitem").filter({ hasText: `${bobDate} · ${bobActivity} · 16 min` })).toHaveCount(1);
    await expect(bobWeek.getByRole("listitem").filter({ hasText: aliceActivity })).toHaveCount(0);
    const aliceWeek = await openWeek(alice);
    await expect(aliceWeek.getByRole("listitem").filter({ hasText: `${aliceDate} · ${aliceActivity} · 14 min` })).toHaveCount(1);
    await expect(aliceWeek.getByRole("listitem").filter({ hasText: bobActivity })).toHaveCount(0);
  });
});
