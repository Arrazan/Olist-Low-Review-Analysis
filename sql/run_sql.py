"""Run a .sql file against olist.db and print each result table.

Windows does not ship the sqlite3 command line tool, so

    sqlite3 olist.db < 02_analysis.sql

only works where that tool was installed separately. Python always has the
sqlite3 module, so this does the same job with nothing to install:

    python run_sql.py 01_clean.sql
    python run_sql.py 02_analysis.sql

Statements that return rows are printed as a table; the rest run quietly.
"""

import io
import os
import sqlite3
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(HERE, 'olist.db')


def split_statements(sql):
    """Split on semicolons that end a statement, ignoring the ones in strings."""
    out, buf, in_string = [], [], False
    i = 0
    while i < len(sql):
        ch = sql[i]
        if ch == "'":
            in_string = not in_string
        if ch == '-' and not in_string and sql[i:i + 2] == '--':
            end = sql.find('\n', i)
            i = len(sql) if end == -1 else end
            continue
        if ch == ';' and not in_string:
            out.append(''.join(buf))
            buf = []
            i += 1
            continue
        buf.append(ch)
        i += 1
    if ''.join(buf).strip():
        out.append(''.join(buf))
    return [s for s in out if s.strip()]


def print_table(cursor):
    cols = [d[0] for d in cursor.description]
    rows = cursor.fetchall()
    cells = [cols] + [['' if v is None else str(v) for v in r] for r in rows]
    width = [max(len(row[i]) for row in cells) for i in range(len(cols))]
    line = '  '.join('-' * w for w in width)
    print('  '.join(c.ljust(w) for c, w in zip(cols, width)))
    print(line)
    for r in cells[1:]:
        print('  '.join(c.rjust(w) if c.replace('.', '').replace('-', '').isdigit()
                        else c.ljust(w) for c, w in zip(r, width)))
    print('(%d rows)\n' % len(rows))


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    path = sys.argv[1]
    if not os.path.isabs(path):
        path = os.path.join(HERE, path)
    if not os.path.exists(DB):
        sys.exit('olist.db not found. Run: python load_olist.py')

    con = sqlite3.connect(DB)
    n = 0
    for stmt in split_statements(io.open(path, encoding='utf-8').read()):
        cur = con.execute(stmt)
        if cur.description:
            n += 1
            print('--- result %d ---' % n)
            print_table(cur)
    con.commit()
    con.close()


if __name__ == '__main__':
    main()
