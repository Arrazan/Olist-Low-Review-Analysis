-- ============================================================================
-- 02_analysis.sql — the four questions, answered in SQL
--
-- Run after 01_clean.sql:
--     sqlite3 olist.db < 02_analysis.sql
--
-- Each query stands alone and prints one small table. Every figure here also
-- appears in the notebook and the README; verify.py asserts that they match.
--
-- One thing to know before reading: the denominator changes between queries,
-- on purpose.
--   * questions about reviews use the 98,322 orders that have a review
--   * questions about lateness use the 96,203 orders that were delivered
--   * questions about the seller's leg use only orders with a carrier date
-- Mixing those up is the easiest way to get a wrong answer here, so each query
-- says in its WHERE clause which population it is talking about.
-- ============================================================================


-- ----------------------------------------------------------------------------
-- Q1. How big is the problem?
--
-- 14.6% of reviewed orders end in 1 or 2 stars. The average score of 4.09 hides
-- this: most customers are happy, and the unhappy ones are concentrated.
-- ----------------------------------------------------------------------------
SELECT
    review_score                                          AS stars,
    COUNT(*)                                              AS orders,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 1)    AS pct_of_reviewed
FROM olist
WHERE review_score IS NOT NULL
GROUP BY review_score
ORDER BY review_score;

SELECT
    COUNT(*)                                  AS reviewed_orders,
    ROUND(AVG(review_score), 2)               AS avg_score,
    SUM(low_review)                           AS low_reviews,
    ROUND(100.0 * AVG(low_review), 1)         AS low_review_rate_pct
FROM olist
WHERE review_score IS NOT NULL;


-- ----------------------------------------------------------------------------
-- Q2. Where do the low reviews come from?
--
-- Every reviewed order is sorted into one of four outcomes. The last one,
-- 'on time, single item', is the order where nothing went wrong on delivery:
-- its 7.5% low-review rate is the floor the others are measured against.
--
-- The three problem outcomes are 18.5% of orders and carry 58.0% of the low
-- reviews. expected_at_baseline asks how many low reviews each group would have
-- had at that floor, so extra_low_reviews is the part delivery can explain.
-- ----------------------------------------------------------------------------
WITH reviewed AS (
    SELECT * FROM olist WHERE review_score IS NOT NULL
),
baseline AS (
    SELECT AVG(low_review) AS rate
    FROM reviewed
    WHERE outcome = 'on time, single item'
),
by_outcome AS (
    SELECT
        outcome,
        COUNT(*)        AS orders,
        SUM(low_review) AS low_reviews
    FROM reviewed
    GROUP BY outcome
)
SELECT
    o.outcome,
    o.orders,
    o.low_reviews,
    ROUND(100.0 * o.low_reviews / o.orders, 1)                       AS low_review_rate_pct,
    ROUND(100.0 * o.orders      / SUM(o.orders)      OVER (), 1)     AS pct_of_orders,
    ROUND(100.0 * o.low_reviews / SUM(o.low_reviews) OVER (), 1)     AS pct_of_low_reviews,
    ROUND(o.orders * b.rate)                                         AS expected_at_baseline,
    ROUND(o.low_reviews - o.orders * b.rate)                         AS extra_low_reviews
FROM by_outcome o
CROSS JOIN baseline b
ORDER BY low_review_rate_pct DESC;


-- ----------------------------------------------------------------------------
-- Q3. Whose fault is a late delivery?
--
-- This is the finding that changed the recommendation. 6.8% of delivered orders
-- arrive late, and in 72.3% of those the seller handed the parcel to the carrier
-- within the promised limit. The lost days are in transit, not in the warehouse,
-- so a seller scorecard would have missed most of the problem.
--
-- Only orders with a carrier date can answer this, which is why 189 orders whose
-- carrier date was impossible had that date discarded in 01_clean.sql rather
-- than being counted as the seller's fault.
-- ----------------------------------------------------------------------------
SELECT
    COUNT(*)                                                  AS delivered_orders,
    SUM(is_late)                                              AS late_orders,
    ROUND(100.0 * AVG(is_late), 1)                            AS late_rate_pct
FROM olist
WHERE order_status = 'delivered';

SELECT
    COUNT(*)                                                  AS late_with_carrier_date,
    SUM(CASE WHEN seller_late = 0 THEN 1 ELSE 0 END)          AS seller_shipped_on_time,
    ROUND(100.0 * AVG(CASE WHEN seller_late = 0 THEN 1.0 ELSE 0.0 END), 1)
                                                              AS seller_on_time_pct,
    ROUND(AVG(handling_days), 1)                              AS avg_days_to_carrier,
    ROUND(AVG(transit_days), 1)                               AS avg_days_in_transit
FROM olist
WHERE order_status = 'delivered'
  AND order_delivered_carrier_date IS NOT NULL
  AND is_late = 1;


-- ----------------------------------------------------------------------------
-- Q4. Is lateness spread over the period, or bunched?
--
-- Bunched. Three months out of twenty hold 48.4% of all late orders while being
-- only 21.7% of delivered orders: November 2017 (Black Friday), then February
-- and March 2018. The late rate in those months is 15.1% against 4.5% in the
-- other seventeen.
--
-- That is what makes the first recommendation a capacity one. A problem spread
-- evenly over twenty months needs a different fix from one that arrives three
-- times.
--
-- SUM() OVER () here gives each month its share of the whole period without a
-- second pass over the table or a subquery repeating the same filter.
-- ----------------------------------------------------------------------------
SELECT
    order_month,
    COUNT(*)                                                     AS delivered_orders,
    SUM(is_late)                                                 AS late_orders,
    ROUND(100.0 * AVG(is_late), 1)                               AS late_rate_pct,
    ROUND(100.0 * SUM(is_late) / SUM(SUM(is_late)) OVER (), 1)   AS pct_of_all_late,
    ROUND(SUM(SUM(is_late)) OVER (ORDER BY order_month)
          * 100.0 / SUM(SUM(is_late)) OVER (), 1)                AS running_pct_of_late
FROM olist
WHERE order_status = 'delivered'
GROUP BY order_month
ORDER BY order_month;

-- the three peak months against the rest
SELECT
    CASE WHEN order_month IN ('2017-11', '2018-02', '2018-03')
         THEN 'Nov 2017, Feb-Mar 2018' ELSE 'the other 17 months' END  AS period,
    COUNT(*)                                                           AS delivered_orders,
    SUM(is_late)                                                       AS late_orders,
    ROUND(100.0 * AVG(is_late), 1)                                     AS late_rate_pct,
    ROUND(100.0 * COUNT(*)     / SUM(COUNT(*))     OVER (), 1)         AS pct_of_delivered,
    ROUND(100.0 * SUM(is_late) / SUM(SUM(is_late)) OVER (), 1)         AS pct_of_late
FROM olist
WHERE order_status = 'delivered'
GROUP BY period
ORDER BY late_rate_pct DESC;
