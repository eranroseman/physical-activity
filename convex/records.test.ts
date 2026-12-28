import { expect, test, vi } from "vitest";
import { api, internal } from "./_generated/api";
import { newPilot, startFixtureRecord } from "./test.setup";

test("consent starts one private record", async () => {
  const { alice, bob } = await newPilot();
  await expect(alice.query(api.records.current, {})).resolves.toBeNull();
  await expect(alice.mutation(api.records.start, { timeZone: "Mars/Olympus" })).rejects.toThrow(
    "INVALID_TIME_ZONE",
  );
  const ids = await Promise.all([startFixtureRecord(alice), startFixtureRecord(alice)]);
  expect(new Set(ids).size).toBe(1);
  await expect(alice.query(api.records.current, {})).resolves.toEqual({
    recordId: ids[0], timeZone: "America/Chicago",
  });
  await expect(bob.query(api.records.current, {})).resolves.toBeNull();
});

test("deletion retires the exact active record", async () => {
  vi.useFakeTimers();
  try {
    const { t, alice, bob } = await newPilot();
    const recordId = await startFixtureRecord(alice);
    const bobsRecordId = await startFixtureRecord(bob);
    const preview = await alice.query(api.records.previewDeletion, { recordId });
    expect(preview.counts).toEqual({ records: 1, activities: 0 });
    await expect(bob.query(api.records.previewDeletion, { recordId })).rejects.toThrow(
      "ACTIVE_RECORD_REQUIRED",
    );
    await expect(bob.mutation(api.records.confirmDeletion, {
      recordId, revision: preview.revision,
    })).rejects.toThrow("ACTIVE_RECORD_REQUIRED");

    // The revision represents a record write after the preview was opened.
    await t.run((ctx) => ctx.db.patch("records", recordId, { revision: preview.revision + 1 }));
    await expect(alice.mutation(api.records.confirmDeletion, {
      recordId, revision: preview.revision,
    })).resolves.toBe("stale");

    const fresh = await alice.query(api.records.previewDeletion, { recordId });
    await expect(alice.mutation(api.records.confirmDeletion, {
      recordId, revision: fresh.revision,
    })).resolves.toBe("deleting");
    await expect(alice.query(api.records.current, {})).resolves.toBeNull();
    await expect(alice.query(api.records.deletionStatus, {})).resolves.toBe("deleting");
    await expect(bob.query(api.records.deletionStatus, {})).resolves.toBeNull();

    const replacementId = await startFixtureRecord(alice);
    expect(replacementId).not.toBe(recordId);
    await expect(alice.mutation(api.records.confirmDeletion, {
      recordId, revision: fresh.revision,
    })).rejects.toThrow("ACTIVE_RECORD_REQUIRED");

    await t.finishAllScheduledFunctions(vi.runAllTimers);
    await expect(alice.query(api.records.deletionStatus, {})).resolves.toBeNull();
    await expect(t.run((ctx) => ctx.db.get("records", recordId))).resolves.toBeNull();
    await expect(alice.query(api.records.current, {})).resolves.toMatchObject({
      recordId: replacementId,
    });
    await expect(bob.query(api.records.current, {})).resolves.toMatchObject({
      recordId: bobsRecordId,
    });
  } finally {
    vi.useRealTimers();
  }
});

test("a revoked invitation blocks access to an existing record", async () => {
  const { t, alice } = await newPilot();
  const recordId = await startFixtureRecord(alice);
  await expect(alice.query(api.records.current, {})).resolves.toMatchObject({ recordId });
  await t.mutation(internal.pilot.setInvite, { email: "alice@example.test", enabled: false });
  await expect(alice.query(api.records.current, {})).rejects.toThrow("INVITATION_REQUIRED");
  await expect(alice.query(api.records.previewDeletion, { recordId })).rejects.toThrow(
    "INVITATION_REQUIRED",
  );
});
