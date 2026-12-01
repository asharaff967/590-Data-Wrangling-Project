-- name: events_by_company_and_timing
-- How many earnings events each company has, and when in the day they came out.
SELECT s.pilot_ticker, e.final_timing, COUNT(*) AS events
FROM earnings_events AS e
JOIN security AS s ON s.permno = e.permno
GROUP BY s.pilot_ticker, e.final_timing
ORDER BY s.pilot_ticker, e.final_timing;

-- name: edgar_vs_ibes_timing
-- Where the EDGAR acceptance time and the I/B/E/S time put the release in different parts of the day.
SELECT s.pilot_ticker, e.ibes_timing, e.edgar_timing, COUNT(*) AS events
FROM earnings_events AS e
JOIN security AS s ON s.permno = e.permno
WHERE e.edgar_agrees_with_ibes = 0
GROUP BY s.pilot_ticker, e.ibes_timing, e.edgar_timing
ORDER BY events DESC;

-- name: ids_valid_on_a_date
-- Every primary ID of each company on one date. Change the date to look up any other day.
SELECT s.pilot_ticker, l.id_type, l.id_value
FROM security AS s
JOIN security_links AS l ON l.permno = s.permno
WHERE l.is_primary = 1
  AND l.valid_from <= '2019-01-02'
  AND (l.valid_to IS NULL OR l.valid_to >= '2019-01-02')
ORDER BY s.pilot_ticker, l.id_type;

-- name: stock_return_on_event_day
-- The stock return on each earnings date. Empty until stock_daily is loaded.
SELECT s.pilot_ticker, e.final_date, e.final_timing, d.ret
FROM earnings_events AS e
JOIN security AS s ON s.permno = e.permno
JOIN stock_daily AS d ON d.permno = e.permno AND d.date = e.final_date
ORDER BY s.pilot_ticker, e.final_date;

-- name: iv_drop_by_company_and_timing
-- Average 30 day implied vol on the last close before the news (day -1) and on day 0, per company.
SELECT s.pilot_ticker, o.final_timing, COUNT(DISTINCT o.period_end) AS events,
       ROUND(AVG(CASE WHEN o.rel_day = -1 THEN o.iv30 END), 4) AS iv_day_minus_1,
       ROUND(AVG(CASE WHEN o.rel_day = 0 THEN o.iv30 END), 4) AS iv_day_0
FROM option_event_window AS o
JOIN security AS s ON s.permno = o.permno
WHERE o.rel_day IN (-1, 0) AND o.status = 'ok'
GROUP BY s.pilot_ticker, o.final_timing
ORDER BY s.pilot_ticker;

-- name: spread_from_quotes
-- Recompute the spread from the quotes: the mean relative spread of the quotes used, on day -1 and day 0, by timing.
SELECT e.final_timing, o.rel_day, COUNT(*) AS quotes, ROUND(AVG(o.rel_spread), 4) AS mean_rel_spread
FROM option_quotes AS o
JOIN earnings_events AS e ON e.permno = o.permno AND e.period_end = o.period_end
WHERE o.used_in_spread = 1 AND o.rel_day IN (-1, 0)
GROUP BY e.final_timing, o.rel_day
ORDER BY e.final_timing, o.rel_day;

-- name: short_straddle_through_earnings
-- Short at-the-money straddle from the day -1 close to the day 0 close, at the midpoint and at real fills.
SELECT s.pilot_ticker, a.final_timing, COUNT(*) AS events,
       ROUND(AVG((a.straddle_mid - b.straddle_mid) / a.straddle_mid), 4) AS mean_pnl_midpoint,
       ROUND(AVG((a.straddle_bid - b.straddle_offer) / a.straddle_mid), 4) AS mean_pnl_real_fills
FROM option_event_straddle AS a
JOIN option_event_straddle AS b
  ON b.permno = a.permno AND b.period_end = a.period_end AND b.rel_day = 0
JOIN security AS s ON s.permno = a.permno
WHERE a.rel_day = -1 AND a.status = 'ok' AND b.status = 'ok'
GROUP BY s.pilot_ticker, a.final_timing
ORDER BY s.pilot_ticker;
