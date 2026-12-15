# What changes when the data moves?

[Project overview](../README.md) · [Model assumptions](assumptions.md)

The estimates below use the supplied [statistics](../data/statistics.json), [cost coefficients](../nosql_sim/constants.py) and [challenge configuration](../challenge/workload.json). Reproduce them from the repository root with `python3 -m nosql_sim all --details`. Each TD explores alternative plans. The challenge fixes the shard keys across models to isolate the effect of document layout.

## C1 · One client's order history

In DB1 through DB4 the order lines are partitioned by client ID. The request reaches one server. Four billion lines divided by ten million clients yields 400 lines per client on average.

| Component in DB1 | Calculation | Bytes |
| --- | --- | ---: |
| Request | One integer predicate and three projection flags | 80 |
| One returned line | Product ID (20) + date (32) + quantity (20) | 72 |
| External network | 80 + 400 × 72 | 28,880 |
| RAM | 1 MB index + 400 × 356 | 1,142,400 |

DB4 reads larger documents because each line includes a product copy. DB5 must contact every product shard to find the client. With 20 distinct products per client, 20 documents supply the same 400 lines. Each product document is 13,441,140 bytes on average. The assumed index reads alone add 1 GB per query across 1,000 servers.

| Model | Documents read | External bytes | RAM bytes | Time (ms) |
| --- | ---: | ---: | ---: | ---: |
| DB1, DB2, DB3 | 400 | 28,880 | 1,142,400 | 0.3345 |
| DB4 | 400 | 28,880 | 1,598,400 | 0.3527 |
| DB5 | 20 | 108,800 | 1,268,822,800 | 1.6656 |

DB5's time increases much less than its estimated emissions because the time calculation allows parallel reads while the emissions calculation includes memory traffic on every server.

## C2 · Stock totals by warehouse

DB1, DB3, DB4 and DB5 partition Stock by warehouse. Each warehouse total is local to one server. DB3 reads product copies along with the stock data, so it has the highest RAM traffic for this query.

DB2 partitions Product by product ID. Each server holds 100 products. Each product has a stock entry for every one of the 200 warehouses, including zero-stock entries. A server therefore processes 20,000 stock entries and produces 200 partial sums. The cluster exchanges 1,000 × 200 × 40 = **8,000,000 bytes** of partial results.

| Model | Shuffle (MB) | Total RAM (GB) | Time (ms) | kg CO₂e |
| --- | ---: | ---: | ---: | ---: |
| DB1, DB4, DB5 | 0 | 3.040016 | 1.088 | 0.085121 |
| DB2 | 8 | 2.786000 | 80.594 | 0.078097 |
| DB3 | 0 | 25.840016 | 5.648 | 0.723521 |

Every plan sends a 40-byte request to 1,000 servers and receives 200 results of 40 bytes. That gives the same 48,000 external bytes per call. Internal shuffle contributes to time and emissions only.

## Choosing a layout for the day

C1 runs 100,000 times and C2 runs 100 times. For DB1 the cumulative duration is 100,000 × 0.000334496 s + 100 × 0.0010880032 s = **33.5584 s**.

| Model | Seconds/day | kg CO₂e/day | External GB/day | Network €/day |
| --- | ---: | ---: | ---: | ---: |
| DB1 | 33.5584 | 11.7426 | 2.8928 | 0.0318208 |
| DB2 | 41.5090 | 11.0401 | 2.8928 | 0.0318208 |
| DB3 | 34.0144 | 75.5826 | 2.8928 | 0.0318208 |
| DB4 | 35.3824 | 13.0194 | 2.8928 | 0.0318208 |
| DB5 | 166.6734 | 3,561.3356 | 10.8848 | 0.1197328 |

Under these assumptions DB1 minimizes cumulative duration. DB2 saves about 0.70 kg CO₂e per simulated day at the cost of 7.95 additional seconds. Both have the same external traffic. If query time takes priority, choose DB1. If query-related emissions take priority, choose DB2. Neither conclusion accounts for writes, machine rental or a production service-level objective.

## How the practical exercises explain the result

### TD01 · Distribution and storage

Stock contains 100,000 × 200 = 20 million documents in DB1. Sharding on product ID gives 20,000 documents per server on average. Sharding on warehouse ID gives the same cluster-wide average, but only 200 servers hold data, each with 100,000 documents. This distinction matters for both memory and elapsed time.

### TD02 · Filters and joins

The table shows the fastest of the tested plans for each query. The code evaluates all five layouts. A shared layout can produce a tie.

| Query | Model | Access pattern | Time (ms) |
| --- | --- | --- | ---: |
| Q1 · One product in one warehouse | DB1, DB4, DB5 | Stock by (IDP, IDW) | 0.04193 |
| Q2 · Names and prices of Apple products | DB1 | Product by brand | 0.156 |
| Q3 · Order lines on a date | DB1, DB2, DB3 | OrderLine by IDP, local date index | 4,384.48 |
| Q4 · Product names and quantities for one warehouse | DB3 | Product embedded in Stock, local IDW index | 112.65 |
| Q5 · Apple products across warehouses | DB2 | Product by brand with embedded stock | 4.2092 |

Q2 illustrates the difference between physical copies and logical results. DB3 sends 10,000 copies for 50 products in 200 warehouses. Deduplicating by product ID leaves 50 logical results. Q5 needs all 10,000 combinations, so DB2 can send 50 products with stock arrays and expand them in the application.

### TD03 · Grouping and top results

Q6 finds the top 100 products by total quantity. On DB1, sharding OrderLine by client ID requires 100 million partial sums, or 4 GB of shuffle. Sharding by product ID keeps each group local. Estimated time drops from 40.1023 s to 0.1017 s.

Q7 asks for the most ordered product for client 125. Partitioning by client ID routes the filter to one worker. That worker can group the expected 400 lines into 20 products without a shuffle. Only the top product needs a detail lookup on DB1. The final row count is one on all five layouts, including the ones with embedded product details.

## Validation boundary

The [small reference dataset](../tests/test_reference_data.py) executes all nine SQL statements in SQLite and checks the result counts against the estimates on a balanced example. The other tests cover projected bytes, network and RAM volumes, access strategies, top limits, daily weighting and invalid SQL. These checks test the formulas internally. No live distributed cluster was measured.
