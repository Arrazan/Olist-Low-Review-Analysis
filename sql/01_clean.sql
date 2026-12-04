-- ============================================================================
-- 01_clean.sql — from eight raw CSV tables to one row per order
--
-- This is the same cleaning the notebook does, written in SQL. Each step is a
-- CTE, so the whole pipeline reads top to bottom and every step can be run on
-- its own by selecting from it.
--
-- Run after load_olist.py:
--     sqlite3 olist.db < 01_clean.sql
--
-- It creates one table, olist, with one row per order. verify.py checks that
-- the row counts here match the notebook exactly.
-- ============================================================================

DROP TABLE IF EXISTS olist;

CREATE TABLE olist AS

-- Step 1. Drop delivered orders that carry no delivery date.
-- Eight orders say 'delivered' but have no arrival date, so there is no way to
-- tell whether they were late. Every other missing delivery date belongs to an
-- order that genuinely never arrived, and those blanks carry information, so
-- they stay.
WITH orders_dated AS (
    SELECT *
    FROM orders
    WHERE NOT (order_status = 'delivered' AND order_delivered_customer_date IS NULL)
),

-- Step 2. Throw away carrier dates that sit outside the order's own timeline.
-- 166 orders were picked up by the carrier before the customer bought them and
-- 23 arrived before they were picked up. The dates are wrong, not the orders,
-- so only the carrier date is discarded; the order stays and still counts as
-- late or on time. This costs us the seller/carrier split on those rows only.
orders_fixed AS (
    SELECT
        order_id,
        customer_id,
        order_status,
        order_purchase_timestamp,
        order_estimated_delivery_date,
        order_delivered_customer_date,
        CASE
            WHEN order_delivered_carrier_date < order_purchase_timestamp THEN NULL
            WHEN order_delivered_customer_date < order_delivered_carrier_date THEN NULL
            ELSE order_delivered_carrier_date
        END AS order_delivered_carrier_date
    FROM orders_dated
),

-- Step 3. Keep January 2017 to August 2018.
-- 2016 holds 329 orders across three months and September-October 2018 hold 20.
-- Those edges are too thin to compare with a full month, so the analysis uses
-- the 20 complete months in between: 99,084 orders, 349 removed.
orders_period AS (
    SELECT *, substr(order_purchase_timestamp, 1, 7) AS order_month
    FROM orders_fixed
    WHERE substr(order_purchase_timestamp, 1, 7) BETWEEN '2017-01' AND '2018-08'
),

-- Step 4. Fold the item lines into one row per order.
-- An order can hold several lines. n_items counts the lines, n_products counts
-- the distinct products and n_sellers the distinct sellers, which is what tells
-- a single parcel apart from an order that ships from several places.
-- shipping_limit_date is the latest promise any seller on the order made.
item_order AS (
    SELECT
        order_id,
        COUNT(order_item_id)        AS n_items,
        COUNT(DISTINCT product_id)  AS n_products,
        COUNT(DISTINCT seller_id)   AS n_sellers,
        SUM(price)                  AS price,
        SUM(freight_value)          AS freight,
        MAX(shipping_limit_date)    AS shipping_limit_date
    FROM order_items
    GROUP BY order_id
),

-- Step 5. The first line of each order gives the seller and the product.
-- When an order has several sellers this is a simplification, and it affects
-- 1,274 orders, 1.3% of the data.
first_item AS (
    SELECT i.order_id, i.seller_id, s.seller_state, t.product_category_name_english AS category
    FROM order_items i
    LEFT JOIN sellers  s ON s.seller_id  = i.seller_id
    LEFT JOIN products p ON p.product_id = i.product_id
    LEFT JOIN category_translation t ON t.product_category_name = p.product_category_name
    WHERE i.order_item_id = 1
),

-- Step 6. One review per order, the one the customer answered last.
-- 547 orders carry more than one review and 814 rows reuse a review_id that
-- belongs to another order, so the raw table cannot be joined as it stands:
-- it would multiply those orders. ROW_NUMBER numbers the reviews of each order
-- newest first and we keep number 1. No order has two reviews answered at the
-- same second, so this picks the same review every time it runs.
ranked_reviews AS (
    SELECT
        order_id, review_score, review_creation_date,
        ROW_NUMBER() OVER (
            PARTITION BY order_id
            ORDER BY review_answer_timestamp DESC
        ) AS rn
    FROM order_reviews
),
one_review AS (
    SELECT order_id, review_score, review_creation_date
    FROM ranked_reviews
    WHERE rn = 1
)

-- Step 7. Put it together and work out the flags the analysis asks about.
SELECT
    o.order_id,
    o.customer_id,
    c.customer_unique_id,
    c.customer_state,
    o.order_status,
    o.order_month,
    o.order_purchase_timestamp,
    o.order_delivered_carrier_date,
    o.order_delivered_customer_date,
    o.order_estimated_delivery_date,
    it.n_items,
    it.n_products,
    it.n_sellers,
    it.price,
    it.freight,
    it.shipping_limit_date,
    fi.seller_id,
    fi.seller_state,
    fi.category,
    r.review_score,
    r.review_creation_date,

    -- days from purchase to arrival, and the days the customer was promised
    (julianday(o.order_delivered_customer_date) - julianday(o.order_purchase_timestamp))
        AS delivery_days,
    (julianday(o.order_estimated_delivery_date) - julianday(o.order_purchase_timestamp))
        AS promised_days,

    -- arrival date minus promised date, in whole days. Both sides are cut back
    -- to the date because the promised date has no time of day: an order that
    -- arrives at 23:00 on the promised day is on time, not a day late.
    CAST(julianday(date(o.order_delivered_customer_date))
         - julianday(date(o.order_estimated_delivery_date)) AS INTEGER)
        AS delay_days,

    -- late means it arrived after the promised date, not merely close to it
    CASE
        WHEN CAST(julianday(date(o.order_delivered_customer_date))
                  - julianday(date(o.order_estimated_delivery_date)) AS INTEGER) > 0
        THEN 1 ELSE 0
    END AS is_late,

    -- the two legs of the journey: the seller's part, then the carrier's part
    (julianday(o.order_delivered_carrier_date) - julianday(o.order_purchase_timestamp))
        AS handling_days,
    (julianday(o.order_delivered_customer_date) - julianday(o.order_delivered_carrier_date))
        AS transit_days,

    -- The seller is late when the parcel left after the date the seller promised.
    -- No carrier date means we cannot tell, so the answer is unknown rather than
    -- no; the queries about the seller's leg exclude those rows. The 739 orders
    -- with no item line have no promised date either, and those count as not
    -- late, which is how the notebook treats them.
    CASE
        WHEN o.order_delivered_carrier_date IS NULL THEN NULL
        WHEN it.shipping_limit_date IS NULL THEN 0
        WHEN o.order_delivered_carrier_date > it.shipping_limit_date THEN 1
        ELSE 0
    END AS seller_late,

    -- 1 and 2 stars are the low reviews this study is about
    CASE WHEN r.review_score <= 2 THEN 1 ELSE 0 END AS low_review,

    -- how the order ended, from the customer's side. Every order lands in
    -- exactly one group, and the order of these branches is the priority:
    -- never arriving beats arriving late, which beats arriving in pieces.
    CASE
        WHEN o.order_status <> 'delivered' THEN 'not delivered'
        WHEN CAST(julianday(date(o.order_delivered_customer_date))
                  - julianday(date(o.order_estimated_delivery_date)) AS INTEGER) > 0
        THEN 'late'
        WHEN it.n_items > 1 THEN 'on time, multi item'
        ELSE 'on time, single item'
    END AS outcome,

    -- true when the review survey went out before the parcel turned up
    CASE
        WHEN r.review_creation_date IS NULL
          OR o.order_delivered_customer_date IS NULL THEN NULL
        WHEN date(r.review_creation_date) < date(o.order_delivered_customer_date) THEN 1
        ELSE 0
    END AS reviewed_before_arrival

FROM orders_period o
LEFT JOIN customers  c  ON c.customer_id = o.customer_id
LEFT JOIN item_order it ON it.order_id   = o.order_id
LEFT JOIN first_item fi ON fi.order_id   = o.order_id
LEFT JOIN one_review r  ON r.order_id    = o.order_id;

CREATE INDEX idx_olist_order ON olist(order_id);
CREATE INDEX idx_olist_month ON olist(order_month);
