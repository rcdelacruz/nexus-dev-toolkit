# /// script
# requires-python = ">=3.11"
# dependencies = ["duckdb==2.0.1"]
# ///
"""Did the SMS reminders reduce no-shows? — a data analysis done with EPAV (nexus v4 data guide).

Question (asked by the clinic manager): did the no-show rate fall after reminders started on 2026-07-01?
Metric:   MET-001 (BRD §7) — appointments marked no-show ÷ appointments that were due (booked or no-show;
          cancellations are not due), per calendar month in Asia/Manila.
Data:     MADE-UP, generated below with a fixed seed (staging has no appointments until the booking tasks
          are built).
          The real version reads staging or a read replica — never writes, never production.

Run:  uv run analysis/no_shows.py
"""

import duckdb

con = duckdb.connect()
con.execute("SELECT setseed(0.29)")
# ── made-up data: 30 doctors in 3 clinics, ~100k appointments in 2026; reminders from 2026-07-01 ──
con.execute("""
CREATE TABLE doctor AS
SELECT i AS id, ['Quezon Ave','Makati','Pasig'][1 + i % 3] AS clinic FROM range(1, 31) t(i);
CREATE TABLE appointment AS
SELECT row_number() OVER () AS id, 1 + (random() * 29)::INT AS doctor_id,
       TIMESTAMPTZ '2026-01-01 09:00:00+08' + to_days(d) + to_minutes(20 * (random() * 26)::INT) AS starts_at,
       -- reminders from day 181 (1 July)
       CASE WHEN r < CASE WHEN d >= 181 THEN 0.09 ELSE 0.18 END THEN 'no_show'
            WHEN r < CASE WHEN d >= 181 THEN 0.19 ELSE 0.28 END THEN 'cancelled' ELSE 'booked' END AS status,
       retry < 0.15 AS retried                                    -- a failed SMS sent again (per appointment)
FROM (SELECT (random() * 364)::INT AS d, random() AS r, random() AS retry FROM range(100000));
-- one reminder per appointment from July; a retried one has two rows. (A random() filter on the join would be
-- evaluated once per attempt number, not per appointment — measured: every appointment got a retry.)
CREATE TABLE reminder AS
SELECT id AS appointment_id, 1 AS attempt FROM appointment
WHERE starts_at >= TIMESTAMPTZ '2026-07-01 00:00:00+08'
UNION ALL
SELECT id, 2 FROM appointment WHERE starts_at >= TIMESTAMPTZ '2026-07-01 00:00:00+08' AND retried;
""")

MONTHLY = """
SELECT strftime(starts_at AT TIME ZONE 'Asia/Manila', '%Y-%m') AS month,
       count(*) FILTER (WHERE status IN ('booked','no_show')) AS due,
       count(*) FILTER (WHERE status = 'no_show') AS no_shows,
       round(100.0 * no_shows / due, 1) AS rate
FROM appointment GROUP BY month ORDER BY month"""


def run(sql):
    return con.execute(sql).fetchall()


rows = run(MONTHLY)
print("MET-001 by month (made-up data)")
for m, due, ns, rate in rows:
    print(f"  {m}  due {due:>5}  no-shows {ns:>4}  {rate:>5} %")

before = run("SELECT sum(no_shows), sum(due) FROM (" + MONTHLY + ") WHERE month < '2026-07'")[0]
after = run("SELECT sum(no_shows), sum(due) FROM (" + MONTHLY + ") WHERE month >= '2026-07'")[0]
rb, ra = 100 * before[0] / before[1], 100 * after[0] / after[1]
print(
    f"\nBefore reminders (Jan–Jun): {rb:.1f} %   After (Jul–Dec): {ra:.1f} %   change: {ra - rb:+.1f} points"
)

# ── the analyst's checks (/validate for analysis) ──
checks = []
checks.append(("same numbers on a second run", run(MONTHLY) == rows))
total = run(
    "SELECT count(*) FILTER (WHERE status IN ('booked','no_show')), "
    "count(*) FILTER (WHERE status = 'no_show') FROM appointment"
)[0]
months_total = (sum(r[1] for r in rows), sum(r[2] for r in rows))
checks.append(("months add up to the table (due, no-shows)", months_total == total))
checks.append(("no status is null", run("SELECT count(*) FROM appointment WHERE status IS NULL")[0][0] == 0))
checks.append(("every rate is between 0 and 100 %", all(0 <= r[3] <= 100 for r in rows)))
utc_month = run("""SELECT count(*) FROM appointment WHERE strftime(starts_at AT TIME ZONE 'UTC', '%Y-%m')
                   <> strftime(starts_at AT TIME ZONE 'Asia/Manila', '%Y-%m')""")[0][0]
checks.append(
    (f"time zone: {utc_month} appointments fall in a different month in UTC — months use Asia/Manila", True)
)
# the odd number: joining reminders multiplies appointments that had a retry
joined = run("""SELECT count(*) FROM appointment a JOIN reminder r ON r.appointment_id = a.id
                WHERE a.status = 'no_show'""")[0][0]
distinct = run("""SELECT count(DISTINCT a.id) FROM appointment a JOIN reminder r ON r.appointment_id = a.id
                  WHERE a.status = 'no_show'""")[0][0]
checks.append(
    (
        f"join fan-out: no-shows with a reminder = {joined} rows but {distinct} appointments — "
        "count DISTINCT",
        joined > distinct,
    )
)
print("\nChecks")
for name, ok in checks:
    print(f"  {'PASS' if ok else 'FAIL'}  {name}")

print(f"""
Answer: on this made-up data the no-show rate fell from {rb:.1f} % to {ra:.1f} % after reminders started
(MET-001).
Caveats: a before/after comparison, not proof the reminders caused it (season, staff, other changes);
the target (≤ 8 %) is not yet met; real numbers need staging data once booking and no-show marking
are built.""")
raise SystemExit(0 if all(ok for _, ok in checks) else 1)
