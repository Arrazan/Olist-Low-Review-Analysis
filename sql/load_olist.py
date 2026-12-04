"""Load the eight Olist CSV files into a SQLite database.

Standard library only: csv and sqlite3 ship with Python, so there is nothing to install.

Run from this folder:

    python load_olist.py

It writes olist.db next to this script, reading the CSV files from ../Dataset.
Running it again rebuilds the database from scratch.

One thing matters more than it looks: an empty field in a CSV is the empty string,
not NULL. Olist leaves the delivery dates empty for orders that never arrived, and
the whole analysis depends on telling "no date" apart from "a date". So every empty
field is written as NULL here. Without that, IS NULL finds nothing and every date
comparison quietly returns the wrong answer.
"""

import csv
import os
import sqlite3
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DATASET = os.path.join(HERE, '..', 'Dataset')
DB = os.path.join(HERE, 'olist.db')

TABLES = {
    'orders': 'olist_orders_dataset.csv',
    'order_items': 'olist_order_items_dataset.csv',
    'order_reviews': 'olist_order_reviews_dataset.csv',
    'order_payments': 'olist_order_payments_dataset.csv',
    'customers': 'olist_customers_dataset.csv',
    'sellers': 'olist_sellers_dataset.csv',
    'products': 'olist_products_dataset.csv',
    'category_translation': 'product_category_name_translation.csv',
}

# columns that hold numbers; everything else stays text, including the timestamps,
# which are 'YYYY-MM-DD HH:MM:SS' and so sort and compare correctly as text
NUMERIC = {
    'review_score', 'order_item_id', 'price', 'freight_value',
    'payment_sequential', 'payment_installments', 'payment_value',
    'product_name_lenght', 'product_description_lenght', 'product_photos_qty',
    'product_weight_g', 'product_length_cm', 'product_height_cm', 'product_width_cm',
}


def load_table(con, table, filename):
    path = os.path.join(DATASET, filename)
    # utf-8-sig, not utf-8: the category translation file starts with a byte order
    # mark, and read as plain utf-8 its first column is named with an invisible
    # character in front, which no query can then refer to
    with open(path, encoding='utf-8-sig', newline='') as fh:
        reader = csv.reader(fh)
        header = next(reader)
        cols = ', '.join(
            '"%s" %s' % (c, 'NUMERIC' if c in NUMERIC else 'TEXT') for c in header
        )
        con.execute('DROP TABLE IF EXISTS "%s"' % table)
        con.execute('CREATE TABLE "%s" (%s)' % (table, cols))
        sql = 'INSERT INTO "%s" VALUES (%s)' % (table, ', '.join('?' * len(header)))
        rows = ([v if v != '' else None for v in row] for row in reader)
        con.executemany(sql, rows)
    n = con.execute('SELECT COUNT(*) FROM "%s"' % table).fetchone()[0]
    return n


def main():
    if not os.path.isdir(DATASET):
        sys.exit('Dataset folder not found: %s' % DATASET)
    if os.path.exists(DB):
        os.remove(DB)
    con = sqlite3.connect(DB)
    try:
        for table, filename in TABLES.items():
            n = load_table(con, table, filename)
            print('%-22s %8s rows' % (table, format(n, ',')))
        con.commit()
        # indexes on the join keys; without them the analysis queries take minutes
        for stmt in (
            'CREATE INDEX idx_items_order ON order_items(order_id)',
            'CREATE INDEX idx_reviews_order ON order_reviews(order_id)',
            'CREATE INDEX idx_payments_order ON order_payments(order_id)',
        ):
            con.execute(stmt)
        con.commit()
    finally:
        con.close()
    print('\nwrote %s' % DB)


if __name__ == '__main__':
    main()
