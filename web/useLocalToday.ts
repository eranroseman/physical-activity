import { Temporal } from "@js-temporal/polyfill";
import { useEffect, useState } from "react";
import { localDateAt } from "../convex/domain/calendar";

export function useLocalToday(timeZone: string): string;
export function useLocalToday(timeZone: string | undefined): string | undefined;
export function useLocalToday(timeZone: string | undefined) {
  const [today, setToday] = useState(() => timeZone && localDateAt(Date.now(), timeZone));
  useEffect(() => {
    if (!timeZone) return;
    const zone = timeZone;
    let timer: ReturnType<typeof setTimeout>;
    function refresh() {
      clearTimeout(timer);
      const now = Temporal.Instant.fromEpochMilliseconds(Date.now()).toZonedDateTimeISO(zone);
      setToday(now.toPlainDate().toString());
      const midnight = now.add({ days: 1 }).startOfDay();
      timer = setTimeout(refresh, midnight.epochMilliseconds - now.epochMilliseconds);
    }
    refresh();
    window.addEventListener("focus", refresh);
    document.addEventListener("visibilitychange", refresh);
    return () => {
      clearTimeout(timer);
      window.removeEventListener("focus", refresh);
      document.removeEventListener("visibilitychange", refresh);
    };
  }, [timeZone]);
  return today;
}
