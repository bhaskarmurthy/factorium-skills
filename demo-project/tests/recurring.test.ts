export interface RecurringSchedule {
  id: string;
  nextRunAt: string;
  intervalDays: number;
}

export function advanceSchedule(schedule: RecurringSchedule): RecurringSchedule {
  const next = new Date(Date.parse(schedule.nextRunAt) + schedule.intervalDays * 86400000);
  return { ...schedule, nextRunAt: next.toISOString() };
}
