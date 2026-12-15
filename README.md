# NoSQL Cost Simulator

**Big Data Structure, ESILV**

[Federico Cellura](https://github.com/Fede233) and [Tommaso Onori](https://github.com/TommasoOnori)

We built this Python simulator during the Big Data Structure course at ESILV to compare five ways of organizing the same retail data in a NoSQL database. We used filter, join and aggregation queries to see how denormalization and sharding affect storage and query costs.

The course scenario assumes 4 billion order lines, 100,000 products and 1,000 servers. The simulator uses JSON schemas and summary statistics to estimate storage, network traffic, memory access, query time, emissions and external network fees. It runs locally without a database server or a large dataset.

## Quick start

From the repository root, run the final challenge with Python 3.10 or later. The simulator and its tests use the standard library.

```bash
python3 -m nosql_sim challenge
```

The first two tables show one execution of each query. The last table weights the estimates by the daily frequencies in [workload.json](challenge/workload.json).

| Daily workload | DB1 | DB2 | DB3 | DB4 | DB5 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Cumulative time (s) | **33.56** | 41.51 | 34.01 | 35.38 | 166.67 |
| Estimated emissions (kg CO₂e) | 11.74 | **11.04** | 75.58 | 13.02 | 3,561.34 |
| External network fees (€) | 0.03182 | 0.03182 | 0.03182 | 0.03182 | 0.11973 |

**DB1 has the lowest estimated time. DB2 has the lowest estimated emissions.** In DB1, stock is partitioned by warehouse, so each warehouse total can be computed locally. DB2 reads fewer bytes from memory but exchanges partial totals across the cluster. [See the calculations and limitations](docs/results.md).

These figures are model estimates. The fee covers external traffic only. The model excludes server rental, storage charges and hardware life-cycle emissions.

## From coursework to the final challenge

The project grew through three practical assignments (TDs). Each stage uses the same schemas and cost model.

| Stage | What it compares | Run |
| --- | --- | --- |
| [TD01 · Data modeling](coursework/td01_data_modeling.py) | Document sizes, total storage and six ways to partition collections | `python3 -m nosql_sim td01 --details` |
| [TD02 · Filters and joins](coursework/td02.sql) | Q1–Q5, including local indexes, scans, nested loops and embedded joins | `python3 -m nosql_sim td02` |
| [TD03 · Aggregations](coursework/td03.sql) | Q6–Q7, including the cost of grouping by a key different from the shard key | `python3 -m nosql_sim td03` |
| [Final challenge](challenge/queries.sql) | The same two queries and daily frequencies across all five layouts | `python3 -m nosql_sim challenge --details` |

### The two challenge queries

- **C1 · 100,000 runs/day.** Retrieve a client's order lines, including product ID, date and quantity. The model estimates 400 rows per client.
- **C2 · 100 runs/day.** Sum stock quantities by warehouse. Each of the 200 warehouses contributes one result row.

### Five layouts for the same data

All models keep categories and supplier details inside each product. Client and warehouse collections remain separate.

| Schema | Product, stock and order line layout | Storage (GB) |
| --- | --- | ---: |
| [DB1](data/schemas/DB1.json) | Three separate collections | 1,432.27 |
| [DB2](data/schemas/DB2.json) | Stock entries inside each product | 1,431.87 |
| [DB3](data/schemas/DB3.json) | A product copy inside each stock entry | 1,454.96 |
| [DB4](data/schemas/DB4.json) | A product copy inside each order line | 5,992.16 |
| [DB5](data/schemas/DB5.json) | Order lines inside each product | 1,352.27 |

DB5 uses the least storage but holds 40,000 order lines per product on average. Reading a client's history touches large product documents even when only a few lines are relevant.

## Explore the model

```bash
# Print volumes and per-stage access statistics
python3 -m nosql_sim challenge --details

# Export every stage as one JSON document
python3 -m nosql_sim all --json > results.json

# Run the tests, including a small in-memory SQLite comparison
python3 -m unittest discover -v
```

To try a different workload, copy [the configuration](challenge/workload.json), change the frequencies or shard keys and pass the new file with `--workload`. For example, setting C1 to zero isolates the warehouse aggregation.

```bash
python3 -m nosql_sim challenge --workload challenge/workload.json
```

The [planner](nosql_sim/planner/) translates a limited set of SQL patterns into [operators](nosql_sim/operators/). The [cost model](nosql_sim/costs.py) converts their byte counts into estimates. See [assumptions and formulas](docs/assumptions.md) for the supported SQL, the interpretation of repeated purchases and the treatment of indexes.

### Optional installation

To run the simulator from another directory, install it in a virtual environment. From the project root on macOS or Linux, run

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install .
nosql-sim challenge
```

The installed command uses the SQL files, schemas and statistics bundled at installation time. During development, run the module from the project root to use local edits immediately.

## Project background

The project grew out of the three practical assignments and the final challenge. The two challenge queries and their frequencies come from the in-class exercise. After the course, the code was reorganized, the documentation was updated and automated tests were added.

## Academic references

The simulator draws on two teaching resources from the Big Data Structure course at ESILV.

- J. Mali and N. Travers, *Practice works & Deliverables* (Big Data Structure, A5). The assignment defines the retail scenario, the five database layouts, the dataset statistics and queries Q1–Q7.
- N. Travers, *Big Data Structure*, lecture slides, “Distributed Cost Model” section. The slides provide the formulas and coefficients used to estimate query time, carbon emissions and external network fees.

The original teaching materials are not redistributed here. Our [model assumptions](docs/assumptions.md) explain how we applied the course material to the simulator.
