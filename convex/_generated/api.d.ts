/* eslint-disable */
/**
 * Generated `api` utility.
 *
 * THIS CODE IS AUTOMATICALLY GENERATED.
 *
 * To regenerate, run `npx convex dev`.
 * @module
 */

import type * as activities from "../activities.js";
import type * as auth from "../auth.js";
import type * as coach from "../coach.js";
import type * as coachGuidance from "../coachGuidance.js";
import type * as coachTurns from "../coachTurns.js";
import type * as coachingFacts from "../coachingFacts.js";
import type * as crons from "../crons.js";
import type * as domain_calendar from "../domain/calendar.js";
import type * as domain_outcomes from "../domain/outcomes.js";
import type * as http from "../http.js";
import type * as pilot from "../pilot.js";
import type * as proposals from "../proposals.js";
import type * as records from "../records.js";
import type * as reminderDelivery from "../reminderDelivery.js";
import type * as reminderSchedule from "../reminderSchedule.js";
import type * as reminders from "../reminders.js";
import type * as weekFixtures from "../weekFixtures.js";
import type * as weekly from "../weekly.js";

import type {
  ApiFromModules,
  FilterApi,
  FunctionReference,
} from "convex/server";

declare const fullApi: ApiFromModules<{
  activities: typeof activities;
  auth: typeof auth;
  coach: typeof coach;
  coachGuidance: typeof coachGuidance;
  coachTurns: typeof coachTurns;
  coachingFacts: typeof coachingFacts;
  crons: typeof crons;
  "domain/calendar": typeof domain_calendar;
  "domain/outcomes": typeof domain_outcomes;
  http: typeof http;
  pilot: typeof pilot;
  proposals: typeof proposals;
  records: typeof records;
  reminderDelivery: typeof reminderDelivery;
  reminderSchedule: typeof reminderSchedule;
  reminders: typeof reminders;
  weekFixtures: typeof weekFixtures;
  weekly: typeof weekly;
}>;

/**
 * A utility for referencing Convex functions in your app's public API.
 *
 * Usage:
 * ```js
 * const myFunctionReference = api.myModule.myFunction;
 * ```
 */
export declare const api: FilterApi<
  typeof fullApi,
  FunctionReference<any, "public">
>;

/**
 * A utility for referencing Convex functions in your app's internal API.
 *
 * Usage:
 * ```js
 * const myFunctionReference = internal.myModule.myFunction;
 * ```
 */
export declare const internal: FilterApi<
  typeof fullApi,
  FunctionReference<any, "internal">
>;

export declare const components: {
  auth: import("@convex-dev/auth/_generated/component.js").ComponentApi<"auth">;
  authGoogle: import("@convex-dev/auth/components/google/_generated/component.js").ComponentApi<"authGoogle">;
  staticHosting: import("@convex-dev/static-hosting/_generated/component.js").ComponentApi<"staticHosting">;
};
