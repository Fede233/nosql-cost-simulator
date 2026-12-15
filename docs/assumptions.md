# Model assumptions and formulas

[Project overview](../README.md) · [Worked results](results.md)

The simulation estimates resource use from the course's retail schema, data statistics and distributed cost model. It assumes warm memory, a balanced cluster and sequential calls within a nested loop. All sizes use decimal units.

## Physical data

[Statistics](../data/statistics.json) describe 10 million clients, 100,000 products, 200 warehouses and 4 billion order lines. Each product has a stock entry in every warehouse, even when the quantity is zero.

| Derived quantity | Calculation | Value |
| --- | --- | ---: |
| Stock entries | products × warehouses | 20,000,000 |
| Order lines per product | order lines / products | 40,000 |
| Order lines per client | order lines / clients | 400 |
| Lines per day | order lines / 365 | ≈ 10,958,904 |
| Products of the example brand | supplied statistic for Apple | 50 |

The model interprets the course's 20 distinct products as the average across a client's order history. That gives 20 relevant product documents in DB5 and 20 matching lines per document on average. The value is configurable as `products_per_client`. It also determines the expected number of candidate products in Q7. This assumption affects DB5's memory estimates substantially.

### Measuring a document

[The schema traversal](../nosql_sim/models.py) counts 12 bytes for each scalar field name, plus its value. Numbers use 8 bytes, dates 20, ordinary strings 80, and descriptions and comments 200. Object containers add no separate overhead. Arrays repeat their element sizes by the average length. Category titles count as individual strings with an average of two per product.

In DB2 and DB5 a nested stock entry or order line inherits its product ID from the parent. DB3 and DB4 retain both the parent IDP and the IDP inside the product copy, as specified by their schemas. A [sample product](../data/product.example.json) illustrates the fields in DB1.

The simulator prices documents at their expected size. It does not enforce a particular database's maximum document size, compression, update or replication policies. Large arrays and duplicated product data would also affect writes and consistency in a deployed system.

## From SQL to a plan

The SQL files contain named statements. Each statement begins with a comment such as `-- Q1`. The [parser](../nosql_sim/planner/sql_parser.py) supports the patterns needed by this project.

- Use the exact table and column names from DB1. Qualify columns with table aliases. The course spelling `idClient` maps to `IDC` on OrderLine.
- Filters use equality and `AND`. Known statistics cover IDP, IDC, IDW, brand and date. The explicit Apple statistic overrides the uniform brand estimate. Separate predicate selectivities multiply.
- The supported two-table join links Product and Stock on IDP, with filters on one side. The filtered collection drives the nested loop. When both entities share a document, one physical access suffices.
- Aggregations sum quantity by product in OrderLine or by warehouse in Stock. Q6 and Q7 use a grouped OrderLine subquery joined to Product, descending order by the sum and a positive limit.
- Q6 uses the 100 products requested in the written description. The course SQL example shows a conflicting limit of one. Q7 keeps one product for client 125. Both statements use consistent aliases in [td03.sql](../coursework/td03.sql).

The parser recognizes these forms without executing SQL. It rejects unsupported functions, aliases and clauses. The simulator estimates counts and costs, so it cannot identify the winning product or its actual sales total.

## Access and network traffic

A filter on every component of the shard key contacts one server. Otherwise, a request goes to all 1,000 servers. The number of servers holding a collection is capped by the number of distinct shard keys. For example, Stock partitioned by warehouse has at most 200 active servers.

Routing itself carries no local index charge. Each indexed access then reads 1 MB per contacted server, including servers that return no rows. A routed lookup uses the local shard-key index and applies any remaining predicates after reading that key's documents. Broadcast lookups use a local index on the filtered fields when available. A full scan reads all documents on the contacted partitions and skips the index read.

Each request contains the filter values with their keys and a 20-byte flag for each projected scalar. A sum adds a 20-byte numeric field. The model counts the actual transmitted fields, which may differ from the final SQL projection.

- **Filter** — external bytes equal contacted servers × request bytes + messages sent × bytes per message.
- **Nested loop** — the outer plan runs once. Each logical outer key triggers an inner lookup. The join key may cross the network even when absent from the final projection.
- **Repeated products** — DB3 and DB4 can send several copies of one product. The application deduplicates by IDP. The cost includes the copies and the ID when required. The model assumes every product occurs in the relevant collection.
- **Embedded arrays** — C1 and Q3 return flattened order lines. Q5 in DB2 transfers one projected product with its stock array, then expands the array locally.
- **Grouping** — a server produces one partial result per local key. If each group is confined to one shard or one worker, shuffle is zero. Otherwise the estimate uses the smaller of the global group count and matching logical rows per worker. This assumes broad, even coverage. Each partial result counts once, including any delivered to the same worker.
- **Top products** — the application receives all grouped results before ranking them. With separate collections it retrieves product details only for the retained keys. With embedded products the grouped messages already carry those fields.

### Time, emissions and fees

For each physical operation, the simulator adds one read and one write per reduced message to the RAM volume. Local work uses groups per worker. Global work divides shuffled messages across at most one receiving server per group, capped by cluster size. Summed memory traffic determines emissions. Memory on the critical path determines duration.

```text
time (s)       = (external B + shuffle B) / 100,000,000
               + critical-path RAM B / 25,000,000,000
carbon (kg)    = (external GB + shuffle GB) × 0.011 + total RAM GB × 0.028
price (EUR)    = external GB × 0.011
daily metric   = 100,000 × metric(C1) + 100 × metric(C2)
```

The [coefficients](../nosql_sim/constants.py) are teaching assumptions. Time sums the estimated durations of sequential operations. Concurrent queries, scheduling, network latency, cold disk reads, sorting and application-side processing are outside the model. The fee excludes internal traffic, VM rental and storage. Carbon estimates cover query traffic and RAM access only.

### Reading JSON output

Run `python3 -m nosql_sim all --json`. TD02 and TD03 group alternatives by query and database. The challenge reports one plan per query and database. Each stage describes one call. Multiply its counters by `iterations` for repeated lookups. Plan costs already include all iterations.

| Field | Meaning |
| --- | --- |
| `rows`, `row_bytes` | Expected final row count and width |
| `documents_read`, `rows_sent` | Physical documents read across workers and messages returned per call |
| `contacted`, `workers` | Servers receiving a request and servers processing matching data |
| `external`, `internal` | External and shuffle volumes in bytes |
| `ram_total`, `ram_critical` | Total and critical-path memory traffic in bytes |
| `seconds`, `kg_co2e`, `euros` | Cost estimates for a plan or the daily workload |

Averages can be fractional. Text tables round row counts for display. The daily comparison uses the unrounded estimates and lists all ties within a relative tolerance of 10⁻¹².
