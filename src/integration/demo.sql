-- Live demo for the final presentation: one earnings event, followed through the database.
-- Run with: make integration-demo   (or: sqlite3 data/processed/integration/group2_options_dataset.sqlite < src/integration/demo.sql)
-- The event is META's Q4 2021 report: released after the close on 2022-02-02, stock fell 26% the next day.
.headers on
.mode column

.print
.print 1. META traded as FB until 2022-06-08. Every ID is joined through the dates it was valid, never by ticker.
SELECT l.id_type, l.id_value, l.valid_from, l.valid_to, l.source
FROM security_links AS l
JOIN security AS s ON s.permno = l.permno
WHERE s.pilot_ticker = 'META'
ORDER BY l.id_type, l.valid_from;

.print
.print 2. The event: date and time of day from each source. I/B/E/S sets the timing; EDGAR and the LLM check it.
SELECT e.period_end, e.final_date, e.ibes_timing, e.edgar_accepted_et, e.llm_timing, e.final_timing
FROM earnings_events AS e
JOIN security AS s ON s.permno = e.permno
WHERE s.pilot_ticker = 'META' AND e.period_end = '2021-12-31';

.print
.print 3. After the close, so day 0 is the next trading day. The same call and put, followed by contract ID.
SELECT o.rel_day, o.date, o.close, ROUND(o.ret, 4) AS ret, o.strike, o.exdate,
       o.straddle_bid, o.straddle_offer, o.status
FROM option_event_straddle AS o
JOIN security AS s ON s.permno = o.permno
WHERE s.pilot_ticker = 'META' AND o.period_end = '2021-12-31' AND o.rel_day BETWEEN -2 AND 1
ORDER BY o.rel_day;

.print
.print 4. Short straddle: sold at the bid, bought back at the offer. Naive date (day -2 to -1) vs correct (day -1 to 0).
SELECT CASE a.rel_day WHEN -2 THEN 'naive' ELSE 'correct' END AS dating,
       a.date AS sell_date, a.straddle_bid AS sell_at, b.date AS buy_date, b.straddle_offer AS buy_at,
       ROUND((a.straddle_bid - b.straddle_offer) / ((a.straddle_bid + a.straddle_offer) / 2), 3) AS pnl_share_of_premium
FROM option_event_straddle AS a
JOIN option_event_straddle AS b
  ON b.permno = a.permno AND b.period_end = a.period_end AND b.rel_day = a.rel_day + 1
JOIN security AS s ON s.permno = a.permno
WHERE s.pilot_ticker = 'META' AND a.period_end = '2021-12-31' AND a.rel_day IN (-2, -1)
ORDER BY a.rel_day;

.print
.print 5. The same trade on all 280 events, correct dating: midpoint fills vs real fills.
SELECT a.final_timing, COUNT(*) AS events,
       ROUND(AVG((a.straddle_mid - b.straddle_mid) / a.straddle_mid), 3) AS mean_pnl_midpoint,
       ROUND(AVG((a.straddle_bid - b.straddle_offer) / a.straddle_mid), 3) AS mean_pnl_real_fills
FROM option_event_straddle AS a
JOIN option_event_straddle AS b
  ON b.permno = a.permno AND b.period_end = a.period_end AND b.rel_day = 0
WHERE a.rel_day = -1 AND a.status = 'ok' AND b.status = 'ok'
GROUP BY a.final_timing;
