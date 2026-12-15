"""Display the same estimates as terminal tables or structured JSON."""

from dataclasses import asdict
from textwrap import fill

from challenge.main import Comparison, winners

from .costs import Cost, Plan


def cost_record(cost: Cost) -> dict:
    return {**asdict(cost), "seconds": cost.seconds, "kg_co2e": cost.kg_co2e, "euros": cost.euros}


def plan_record(plan: Plan) -> dict:
    return {**asdict(plan), "description": plan.description, "cost": cost_record(plan.cost)}


def challenge_record(result: Comparison) -> dict:
    return {
        "runs_per_day": result.frequencies,
        "queries": {
            name: {db: plan_record(plan) for db, plan in plans.items()}
            for name, plans in result.plans.items()
        },
        "daily": {db: cost_record(cost) for db, cost in result.daily.items()},
        "winners": winners(result.daily),
    }


def show_model(model: dict, details: bool) -> None:
    print("TD01  Storage (decimal GB)")
    for name, db in model["databases"].items():
        print(f"{name}  {db['gb']:>13,.6f} GB")
        if details:
            for table, col in db["collections"].items():
                print(
                    f"  {table:<12} {col['keys']:>8,.0f} keys  "
                    f"{col['document_bytes']:>12,.0f} B/doc  {col['documents']:>14,} docs  "
                    f"{col['gb']:>12,.6f} GB"
                )
    print(f"\n{'Shard':<19}{'Docs/server':>14}{'Keys/server':>14}{'Active':>10}{'Docs/active':>15}")
    for key, dist in model["sharding"].items():
        print(
            f"{key:<19}{dist['documents_per_server']:>14,.0f}{dist['distinct_per_server']:>14,.1f}"
            f"{dist['working_servers']:>10,}{dist['documents_per_worker']:>15,.0f}"
        )


def show_plans(title: str, plans: dict[str, list[Plan]], details: bool) -> None:
    print(f"\n{title}")
    print(f"{'DB':<4}{'Rows':>13}{'B/row':>7}{'Seconds':>13}{'kg CO2e':>13}{'EUR':>13}")
    for db, options in plans.items():
        for plan in options:
            cost = plan.cost
            print(
                f"{db:<4}{plan.rows:>13,.0f}{plan.row_bytes:>7,.0f}{cost.seconds:>13.6g}"
                f"{cost.kg_co2e:>13.6g}{cost.euros:>13.6g}"
            )
            print(
                fill(plan.description, width=88, initial_indent="    ", subsequent_indent="      ")
            )
            if details:
                for s in plan.stages:
                    print(
                        f"    {s.collection} per call | {s.contacted:,} contacted"
                        f" | {s.workers:,.0f} active | {s.documents_read:,.0f} docs read"
                    )
                    print(
                        f"      {s.request_bytes:,.0f} B request | {s.rows_sent:,.0f} messages"
                        f" | {s.message_bytes:,.0f} B/message"
                    )
                    if s.local_groups:
                        print(f"      {s.local_groups:,.0f} groups per active server")
                print(
                    f"    Total bytes | external {cost.external:,.0f}"
                    f" | shuffle {cost.internal:,.0f} | RAM {cost.ram_total:,.0f}"
                )


def show_challenge(result: Comparison, details: bool) -> None:
    for name, plans in result.plans.items():
        title = f"{name}  One execution ({result.frequencies[name]:,} runs/day)"
        show_plans(title, {db: [plan] for db, plan in plans.items()}, details)

    print("\nDaily workload estimates")
    print(f"{'DB':<5}{'Seconds':>14}{'kg CO2e':>15}{'Network EUR':>16}")
    for db, cost in result.daily.items():
        print(f"{db:<5}{cost.seconds:>14,.6f}{cost.kg_co2e:>15,.6f}{cost.euros:>16,.8f}")
    print()
    best = winners(result.daily)
    for metric, label in [
        ("seconds", "Lowest cumulative time"),
        ("kg_co2e", "Lowest emissions"),
        ("euros", "Lowest external network fees"),
    ]:
        print(f"{label:<30} {', '.join(best[metric])}")
