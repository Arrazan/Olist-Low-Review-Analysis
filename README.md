# Where Do Olist's 1–2 Star Reviews Come From?

A data analysis of 99,084 orders from Olist, a Brazilian e-commerce platform, to find out why customers leave low reviews and what operations should fix first. The work is one notebook with the cleaning, the analysis, 42,241 labelled customer comments, a logistic regression and a sized list of recommendations.

**Business question:** where do the 1–2 star reviews come from, and which fix comes first?

## What I found

- **14.6%** of reviewed orders end in 1–2 stars. The rate is not growing: June–August 2018 are the lowest months of the period.
- Late, undelivered and multi-item orders are **18.5%** of orders and **58.0%** of low reviews.
- Lateness is the strongest driver. With the other drivers held equal, a late order has **8.51** times the odds of a low review.
- In **72.3%** of late orders the seller shipped on time. The lost days sit in transit, and three months hold **48.4%** of late orders.
- From 3 to 5 days late, orders whose survey went out before the parcel arrived get 31 to 45 points more low reviews than orders at the same delay surveyed after arrival.
- **7,886** comments ask for something: their order, a missing item, a refund or an exchange.

![Survey timing at the same delay](images/survey_same_delay.png)

## What customers say and want

Every comment has a main topic, a customer want, a recommend flag and the stars the customer gave. The score of a comment is those stars: each label is summarised by comments, average stars and share of 1–2 stars. There is no separate sentiment score.

![Comments by main topic](images/comments_by_topic.png)

| Main topic | Comments | Avg stars | 1–2 stars | Read the count as |
|---|---:|---:|---:|---|
| Not Received | 3,752 | 1.49 | 85.1% | close |
| Missing Item | 2,881 | 1.93 | 70.2% | a maximum |
| Wrong Item | 1,002 | 1.99 | 68.8% | a minimum |
| Damaged or Defective | 1,490 | 2.41 | 55.8% | close |
| Poor Quality | 2,062 | 2.61 | 48.0% | a minimum |
| Late Delivery | 1,233 | 2.84 | 42.4% | a minimum |
| Other Complaint | 3,824 | 2.85 | 42.9% | direction only |
| Good Delivery | 10,341 | 4.79 | 0.7% | close |
| Good Product | 4,943 | 4.70 | 1.5% | direction only |
| General Praise | 8,171 | 4.66 | 1.9% | direction only |
| Unclear | 2,542 | 3.63 | 25.5% | direction only |

| Customer want | Comments | Avg stars |
|---|---:|---:|
| Get My Order | 3,437 | 1.51 |
| Send Missing Item (a maximum) | 2,721 | 1.95 |
| Exchange or Return | 905 | 1.99 |
| Refund or Cancel | 823 | 1.38 |

The full list is in [`Labelling/Olist Comment Labels.xlsx`](Labelling/). The `comment-data` sheet has one row per comment and `label-summary` has live formulas and the rule behind each label. Numbers that could be a phone, a document or a tracking code are masked.

## How far to trust the labels

The labels come from word rules on the Portuguese text. The first version had 14 labels and looked strong on the comments it was written from (88.7%), then scored 66.2% on 400 unseen comments. I cut the labels to 11, widened the word lists and froze the rules. A fresh set of 300 comments was then labelled blind, before seeing what the rules said about them.

| Result on the 300 fresh comments | Agreement |
|---|---:|
| Complaint against praise | 90.3% |
| Customer want | 88.3% |
| Recommend | 98.7% |
| Main topic | 69.0% (73.0% weighted by the real star mix) |

The split between complaints and praise can be relied on, and single topics show a direction. A small text model trained on the same labels reached 71.0%, six comments more out of 300, so I kept the rules because anyone can read why a comment got its label. The first-round rules and that model are not in this repository, so those scores cannot be rerun here. The reference labels were written by Claude, the AI assistant that also wrote the rules, and no second reader checked them, so this measures agreement with one reader.

## Recommendations

| Move | Owner | When |
|---|---|---|
| 1. Prepare RJ and the peak weeks: second carrier, transit trigger | Logistics | Next quarter |
| 2. Add 5 to 7 days to the promised date on RJ, BA, CE and ES | Product | Now |
| 3. Hold the survey until the parcel has arrived | Customer Experience | Now |
| 4. Handle split parcels and short shipments apart | Product, Seller Operations | Structural |
| 5. Cut the orders that never arrive | Seller Operations, Logistics | Structural |
| 6. Put 25 sellers on a scorecard | Seller Operations | Now |
| 7. Route comments that ask for something | Customer Experience | Now |

Owners and timing are my judgement. The promised-date lever is computed as a ceiling (248 to 442 fewer low reviews). The other sized levers are labelled assumptions in the notebook. Together they take the rate from 14.6% to between 13.7% and 12.7%.

## Repository

```text
Notebook/Olist_Low_Review_Analysis.ipynb   the analysis, executed, with every output
Notebook/comment_gold_labels.csv           1,000 reference labels used to check the rules
Dataset/                                   the eight Olist CSV files the notebook reads
Labelling/Olist Comment Labels.xlsx        every labelled comment, in one workbook
sql/                                       the same cleaning and findings in SQL
images/                                    charts used in this file
```

## The same thing in SQL

`sql/` answers four of the questions above in SQL instead of pandas, against the same
eight CSV files loaded into SQLite. It is not a second analysis. It is the same figures
reached another way, so a reader can see they belong to the data and not to one tool.

```text
sql/load_olist.py    loads the eight CSV files into olist.db (standard library only)
sql/01_clean.sql     the cleaning, as chained CTEs, into one row per order
sql/02_analysis.sql  the four questions, one small result table each
sql/run_sql.py       runs a .sql file and prints its results
sql/verify.py        asserts every count against the notebook, and reports pass or fail
```

```bash
cd sql
python load_olist.py       # about a minute, writes olist.db
python verify.py           # runs 01_clean.sql, then checks 41 figures
python run_sql.py 02_analysis.sql
```

Nothing to install: `csv` and `sqlite3` ship with Python. `olist.db` is about 130 MB and
is rebuilt from `Dataset/`, so it is not kept in the repository.

`verify.py` compares integer counts, not rounded percentages, because a rounded
percentage can hide a handful of wrong rows. All 41 checks pass.

One check is worth reading before the others. The notebook reports that the three
problem outcomes carry **58.1%** of low reviews, and so did this file. That figure comes
from a table that rounds each outcome's share to one decimal and then adds the three up:
15.0 + 27.7 + 15.4. Each row was nudged up by its own rounding and the three errors
compound. Counted in one division it is 8,347 low reviews of 14,381, which is **58.0%**.
A tenth of a point changes nothing about the finding, but 58.0 is the number the data
gives, so it is the one above. `verify.py` reproduces both routes, so the difference is
on the record rather than a matter of opinion.

The SQL, its comments and this section were written by Claude, the same AI assistant that
wrote the labelling rules described above.

What the SQL covers, and what it does not: the descriptive findings, the four outcomes,
the seller and carrier split, and the monthly pattern. The logistic regression that
gives lateness **8.51** times the odds of a low review, and the comment labelling, stay
in the notebook.

## How this repository was put together

Two things are true about this work at the same time, and both belong on the record.

**It is meant to be repeated.** Nothing here rests on a figure you have to take on trust.
The notebook is committed with every cell executed and every output kept, so the numbers in
this file can be read straight off it. `sql/verify.py` goes further and reaches 41 of those
figures a second way, in SQL against the same eight CSV files, comparing integer counts
rather than rounded percentages. The data is public, the dependencies are pinned below, and
the SQL side needs nothing installed at all. If a number here is wrong, running the thing
will say so.

**It was built with an AI assistant, and checked by me.** Claude wrote the labelling rules,
the SQL and the parts of this file that describe them, as the two notes above already say.
What that does not change is who decided what goes in. The business question, the eleven
labels and what each one is allowed to claim, the owners and timing on the recommendations,
and the decision to publish a figure or drop it, are mine.

So is the last word on whether a check has passed. Nothing is quoted here that was not
read back against the executed notebook's own output first. The review text in
`Dataset/olist_order_reviews_dataset.csv` and in the labelling workbook was gone through
cell by cell after masking, and the remaining columns confirmed untouched. The one
correction this repository carries, 58.1% to 58.0%, came out of exactly that habit: the
figure looked fine until the two routes were counted against each other, and `verify.py`
now runs both, so the difference stays on the page instead of resting on whoever is
speaking.

An analysis nobody can rerun is an opinion, and an analysis nobody checked is a guess.
This one is neither, and the paragraphs above are there so a reader can tell which parts
of it to attribute to whom.

## Run it yourself

Python 3.13.

```bash
pip install pandas==2.3.3 numpy==2.3.5 scipy==1.16.3 matplotlib==3.10.6 seaborn==0.13.2 statsmodels==0.14.5 jupyter
```

Open the notebook from the `Notebook` folder and run all cells. The last cell also writes a cleaned table to `Dataset/olist_orders_clean.csv`.

## Limitations

The study is observational, so it shows which orders get low reviews and cannot prove what a fix would change. The data has no carrier name, no traffic, no conversion and no cost. An order has one delivery date even when it ships in several parcels. 99.2% of orders have a review, far above what an optional survey usually gets, and the dataset does not explain why. The notebook lists these in full.


## Data and licence

The data is the [Brazilian E-Commerce Public Dataset by Olist](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce) from Kaggle, licensed [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/). `Dataset/` holds the eight CSV files the notebook uses. The geolocation file is left out because the analysis stops at state level. In the reviews file, numbers in the comments that could be a phone, a document or a tracking code are masked, and nothing else was changed.

Everything in this repository is shared under the same CC BY-NC-SA 4.0 licence, with attribution to Olist.
