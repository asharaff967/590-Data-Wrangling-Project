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
