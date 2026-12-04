"""Check that the SQL reproduces the notebook, number for number.

The point of the SQL is not to produce new findings. It is to arrive at the ones
already in the notebook and the README by a different route, so a reader can see
the figures are a property of the data and not of one tool.

Every expected value below is copied from an executed cell of
Notebook/Olist_Low_Review_Analysis.ipynb. Counts are compared as integers, not as
rounded percentages, because a rounded percentage can hide a handful of wrong rows.

Run from this folder, after load_olist.py:

    python verify.py

It runs 01_clean.sql itself, then reports PASS or FAIL per check and exits
non-zero if anything failed.
"""

import io
import os
import sqlite3
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(HERE, 'olist.db')

checks = []


def check(name, got, want):
    checks.append((name, got, want, got == want))


def main():
    if not os.path.exists(DB):
        sys.exit('olist.db not found. Run: python load_olist.py')

    con = sqlite3.connect(DB)
    one = lambda sql, *a: con.execute(sql, a).fetchone()[0]

    # ---- the raw tables, before any cleaning ---------------------------------
    check('orders in the CSV', one('SELECT COUNT(*) FROM orders'), 99441)
    check('reviews in the CSV', one('SELECT COUNT(*) FROM order_reviews'), 99224)
    check('item lines in the CSV', one('SELECT COUNT(*) FROM order_items'), 112650)

    # ---- the cleaning steps, counted where the notebook counts them ----------
    check(
        "delivered orders with no delivery date",
        one("""SELECT COUNT(*) FROM orders
               WHERE order_status = 'delivered'
                 AND order_delivered_customer_date IS NULL"""),
        8,
    )
    check(
        'orders left after dropping those',
        one("""SELECT COUNT(*) FROM orders
               WHERE NOT (order_status = 'delivered'
                          AND order_delivered_customer_date IS NULL)"""),
        99433,
    )
    # the notebook discards these carrier dates before narrowing the period,
    # so the count belongs to the 99,433 rows, not to the 99,084
    check(
        'carrier dates outside the timeline',
        one("""SELECT COUNT(*) FROM orders
               WHERE NOT (order_status = 'delivered'
                          AND order_delivered_customer_date IS NULL)
                 AND (order_delivered_carrier_date < order_purchase_timestamp
                      OR order_delivered_customer_date < order_delivered_carrier_date)"""),
        189,
    )
    check(
        'orders removed by the period filter',
        one("""SELECT COUNT(*) FROM orders
               WHERE NOT (order_status = 'delivered'
                          AND order_delivered_customer_date IS NULL)
                 AND substr(order_purchase_timestamp, 1, 7)
                     NOT BETWEEN '2017-01' AND '2018-08'"""),
        349,
    )
    check(
        'reviews left after keeping one per order',
        one("""SELECT COUNT(*) FROM (
                 SELECT ROW_NUMBER() OVER (PARTITION BY order_id
                        ORDER BY review_answer_timestamp DESC) AS rn
                 FROM order_reviews) WHERE rn = 1"""),
        98673,
    )
    check(
        'orders carrying more than one review',
        one("""SELECT COUNT(*) FROM (
                 SELECT order_id FROM order_reviews
                 GROUP BY order_id HAVING COUNT(*) > 1)"""),
        547,
    )

    # ---- the cleaned table --------------------------------------------------
    check('rows in olist', one('SELECT COUNT(*) FROM olist'), 99084)
    check('order_id is unique',
          one('SELECT COUNT(*) - COUNT(DISTINCT order_id) FROM olist'), 0)
    check('first month', one('SELECT MIN(order_month) FROM olist'), '2017-01')
    check('last month', one('SELECT MAX(order_month) FROM olist'), '2018-08')
    check('orders with more than one seller',
          one('SELECT COUNT(*) FROM olist WHERE n_sellers > 1'), 1274)
    check('orders with no item line',
          one('SELECT COUNT(*) FROM olist WHERE n_items IS NULL'), 739)

    # ---- how big the review problem is --------------------------------------
    check('reviewed orders',
          one('SELECT COUNT(*) FROM olist WHERE review_score IS NOT NULL'), 98322)
    check('low reviews (1-2 stars)',
          one('SELECT SUM(low_review) FROM olist WHERE review_score IS NOT NULL'), 14381)
    for star, want in ((1, 11262), (2, 3119), (3, 8110), (4, 18986), (5, 56845)):
        check('orders at %d star' % star,
              one('SELECT COUNT(*) FROM olist WHERE review_score = ?', star), want)

    # ---- the four outcomes --------------------------------------------------
    outcomes = {
        'not delivered':        (2762, 2153),
        'late':                 (6378, 3981),
        'on time, multi item':  (9008, 2213),
        'on time, single item': (80174, 6034),
    }
    for name, (orders, low) in outcomes.items():
        row = con.execute(
            """SELECT COUNT(*), SUM(low_review) FROM olist
               WHERE review_score IS NOT NULL AND outcome = ?""", (name,)).fetchone()
        check('%s: orders' % name, row[0], orders)
        check('%s: low reviews' % name, row[1], low)

    # The headline split. These two are computed from the totals: add the rows
    # up first, divide once, round once.
    share_orders, share_low = con.execute(
        """SELECT
             ROUND(100.0 * SUM(CASE WHEN outcome <> 'on time, single item'
                                    THEN 1 ELSE 0 END) / COUNT(*), 1),
             ROUND(100.0 * SUM(CASE WHEN outcome <> 'on time, single item'
                                    THEN low_review ELSE 0 END) / SUM(low_review), 1)
           FROM olist WHERE review_score IS NOT NULL""").fetchone()
    check('three problem outcomes, % of orders', share_orders, 18.5)

    # 58.0, not the 58.1 the notebook and the README print.
    #
    # The notebook builds a table with one row per outcome, rounds each row's
    # share to one decimal, and then adds the three rows up: 15.0 + 27.7 + 15.4
    # = 58.1. Each row was pushed up by its own rounding and the three errors
    # add. Taken in one go the share is 8,347 of 14,381 = 58.042%, which rounds
    # to 58.0.
    #
    # The gap is a tenth of a point and changes nothing about the finding, but
    # 58.0 is the figure that comes from the data, so it is the one checked here.
    check('three problem outcomes, % of low reviews', share_low, 58.0)

    # and the notebook's own route, reproduced so the difference is visible
    # rather than merely asserted
    parts = con.execute(
        """SELECT ROUND(100.0 * SUM(low_review)
                        / (SELECT SUM(low_review) FROM olist
                           WHERE review_score IS NOT NULL), 1)
           FROM olist
           WHERE review_score IS NOT NULL AND outcome <> 'on time, single item'
           GROUP BY outcome""").fetchall()
    check('same share as the notebook computes it, rounding each outcome first',
          round(sum(p[0] for p in parts), 1), 58.1)

    # ---- late deliveries ----------------------------------------------------
    check('delivered orders',
          one("SELECT COUNT(*) FROM olist WHERE order_status = 'delivered'"), 96203)
    check('late orders',
          one("SELECT SUM(is_late) FROM olist WHERE order_status = 'delivered'"), 6531)
    check(
        'late orders where the seller shipped on time, %',
        one("""SELECT ROUND(100.0 * AVG(CASE WHEN seller_late = 0 THEN 1.0 ELSE 0.0 END), 1)
               FROM olist
               WHERE order_status = 'delivered'
                 AND order_delivered_carrier_date IS NOT NULL
                 AND is_late = 1"""),
        72.3,
    )
    check(
        'seller shipped after the limit, % of delivered orders',
        one("""SELECT ROUND(100.0 * AVG(seller_late), 1) FROM olist
               WHERE order_status = 'delivered'
                 AND order_delivered_carrier_date IS NOT NULL"""),
        8.9,
    )

    # ---- the three peak months ---------------------------------------------
    peak = ('2017-11', '2018-02', '2018-03')
    row = con.execute(
        """SELECT
             ROUND(100.0 * SUM(CASE WHEN order_month IN (?, ?, ?)
                                    THEN 1 ELSE 0 END) / COUNT(*), 1),
             ROUND(100.0 * SUM(CASE WHEN order_month IN (?, ?, ?)
                                    THEN is_late ELSE 0 END) / SUM(is_late), 1)
           FROM olist WHERE order_status = 'delivered'""", peak + peak).fetchone()
    check('peak months, % of delivered orders', row[0], 21.7)
    check('peak months, % of late orders', row[1], 48.4)
    check(
        'late rate in the peak months, %',
        one("""SELECT ROUND(100.0 * AVG(is_late), 1) FROM olist
               WHERE order_status = 'delivered'
                 AND order_month IN (?, ?, ?)""", *peak),
        15.1,
    )
    check(
        'late rate in the other 17 months, %',
        one("""SELECT ROUND(100.0 * AVG(is_late), 1) FROM olist
               WHERE order_status = 'delivered'
                 AND order_month NOT IN (?, ?, ?)""", *peak),
        4.5,
    )

    con.close()

    # ---- report -------------------------------------------------------------
    width = max(len(n) for n, _, _, _ in checks)
    failed = 0
    for name, got, want, ok in checks:
        if not ok:
            failed += 1
        print('%-5s %-*s  got %-12s want %s'
              % ('PASS' if ok else 'FAIL', width, name, got, want))
    print('\n%d checks, %d failed' % (len(checks), failed))
    return 1 if failed else 0


def run_clean():
    """Rebuild the olist table from the raw tables."""
    con = sqlite3.connect(DB)
    con.executescript(io.open(os.path.join(HERE, '01_clean.sql'), encoding='utf-8').read())
    con.commit()
    con.close()


if __name__ == '__main__':
    if not os.path.exists(DB):
        sys.exit('olist.db not found. Run: python load_olist.py')
    run_clean()
    sys.exit(main())
