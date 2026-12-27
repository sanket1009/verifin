# Data notes

What is unusual about this data, and what the project does about it. Every number here was checked against the database on 2026-12-27.

## What is loaded

The source is the SEC's Financial Statement Data Sets: the numbers companies tag in their 10-K filings.

| Table | Rows | What it holds |
|---|---|---|
| `companies` | 500 | S&P 500 companies, from a list dated 2026-12-08 |
| `filings` | 3,373 | Their 10-Ks, filed from January 2020 to September 2026 |
| `facts` | 2,334,625 | Every US dollar number in those filings |
| `annual_values` (a view) | 477,082 | One number per company, item and year |

Most questions use `annual_values`. It keeps full-year numbers and year-end balances for the whole company, and leaves out quarters and parts of a company.

## Companies change numbers they already reported

A 10-K repeats earlier years, and the repeated number is sometimes different. This is called a restatement. Pfizer first reported 2022 revenue of $100,330 million. Its 10-K for 2024 shows $101,175 million for the same year.

This happens in 14,760 rows of `annual_values` (3.1%).

**Decision:** `value` is the newest number and `first_value` is the first one. A plain question gets the newest number. A question that says "as first reported" gets the first one.

## A change of item name can hide a restatement

Pfizer reported its 2020 revenue under one item name in its first two 10-Ks and under another in the third:

| 10-K for | Item | 2020 revenue |
|---|---|---|
| 2020 | `RevenueFromContractWithCustomerExcludingAssessedTax` | $41,908 million |
| 2021 | `RevenueFromContractWithCustomerExcludingAssessedTax` | $41,651 million |
| 2022 | `Revenues` | $41,651 million |

The view treats these as two items, so the `Revenues` row does not show that the number ever changed. The open book baseline got this question wrong for that reason.

**Decision:** not fixed. An "as first reported" question has to be answered from the original filing, not from `first_value` alone.

## The same idea has different item names

In 2024, 203 companies have a `Revenues` row and 266 have `RevenueFromContractWithCustomerExcludingAssessedTax`. Some have both, with different numbers. Walmart's 2024 rows are $648,125 million for all revenue and $642,637 million without membership fees and other income.

**Decision:** `reference/concepts.csv` lists the item names for 13 common ideas such as revenue and net income, in the order they should be tried.

## Some rows look almost the same

Boeing has three net losses for 2024:

| Item | Amount | Meaning |
|---|---|---|
| `NetIncomeLoss` | -$11,817 million | The part that belongs to Boeing's shareholders |
| `ProfitLoss` | -$11,829 million | The whole loss, including outside owners of its subsidiaries |
| `NetIncomeLossAvailableToCommonStockholdersBasic` | -$11,875 million | After dividends on preferred shares |

All three are correct, and they answer different questions.

**Decision:** "net income" means `NetIncomeLoss`. Gold set questions say "attributable to shareholders" where the difference matters.

## The SEC's fiscal year label is not reliable

119 companies end their year in a month other than December. The `fy` column in `filings` does not treat them all the same way. Walmart's year ended January 2025 is labeled 2024, but its year ended January 2026 is labeled 2026. No filing is labeled 2025.

**Decision:** `fy` is not used. `annual_values` uses the calendar year in which the period ends, so Walmart's year ended January 2024 is 2024. This is a rule of this project, and a user may mean something else. "Walmart's revenue in 2024" is therefore an unclear question.

## Dates are rounded to the end of the month

Every date in `annual_values` is the last day of a month. Costco's 2022 year ended on August 28 and is stored as August 31. Apple's 2024 year ended on September 28 and is stored as September 30.

**Decision:** match on month and year, never on the exact day.

## Earnings per share is missing for companies with several share classes

Berkshire Hathaway earned $61,900 per Class A share and $41.27 per Class B share in 2024. Both numbers are in `facts`, marked with their share class. `annual_values` keeps only numbers for the whole company, so it has neither.

11 companies have no earnings per share in the view, including Visa, Airbnb and Hershey.

**Decision:** for these companies, read the numbers from `facts` and show every class. Per-share amounts are never added to or scaled like dollar totals.

## Assets do not simply equal liabilities plus equity

Using the items `Liabilities` and `StockholdersEquity`, the rule holds exactly in only 2,044 of 4,509 balance sheets (45%). Outside owners of subsidiaries are reported on separate lines. 137 companies never report a total for liabilities at all.

Companies also report `LiabilitiesAndStockholdersEquity`, which includes everything. It equals `Assets` in all 6,780 balance sheets that have both.

**Decision:** the verifier checks `Assets` against `LiabilitiesAndStockholdersEquity`, with both numbers from the same filing. Taking the newest number for each can mix two filings, and then 42 of 3,887 do not match.

## Only US dollar numbers are loaded

Share counts, employee counts and percentages are not in the database. Questions about them are marked as unanswerable in the gold set, even when the 10-K has the answer.

## Missing means not reported

None of the 13 banks in the data has an operating income row for 2020 to 2025. Their income statements do not have that line.

**Decision:** say that the number is not reported. Never use a similar one, such as income before taxes, in its place.

## The company list is today's list

The 500 companies are the S&P 500 in December 2026. Companies that left the index, failed or were bought between 2020 and 2026 are missing. Averages over these companies probably look better than the real market did.

Three smaller points:

- SharkNinja is left out because it files a 20-F and not a 10-K.
- Honeywell Aerospace and Vylor are in the list but have no 10-K in the data.
- Seven companies, including ExxonMobil and BlackRock, changed their SEC company number. `reference/cik_predecessors.csv` links the old number to the new one. Always join on `company_cik`.
