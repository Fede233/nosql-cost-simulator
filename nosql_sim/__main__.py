"""Command-line entry point for the course exercises and the challenge."""

import argparse
import json
from pathlib import Path

from challenge import main as challenge
from coursework import td01_data_modeling, td02_filters_and_joins, td03_aggregations

from . import reporting
from .models import load_catalog

EXERCISES = {"td02": td02_filters_and_joins, "td03": td03_aggregations}
COMMANDS = ("td01", *EXERCISES, "challenge")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Compare simulated NoSQL storage and query costs.")
    parser.add_argument("stage", nargs="?", choices=(*COMMANDS, "all"), default="challenge")
    display = parser.add_mutually_exclusive_group()
    display.add_argument(
        "--details", action="store_true", help="Show document and operator statistics"
    )
    display.add_argument("--json", action="store_true", help="Write machine-readable results")
    parser.add_argument("--workload", type=Path, help="Override the challenge workload JSON")
    args = parser.parse_args(argv)
    if args.workload and args.stage not in {"challenge", "all"}:
        parser.error("--workload requires challenge or all")
    output = {}
    try:
        catalog = load_catalog()
        for stage in COMMANDS if args.stage == "all" else (args.stage,):
            if stage == "td01":
                model = td01_data_modeling.run(catalog)
                if args.json:
                    output[stage] = model
                else:
                    reporting.show_model(model, args.details)
            elif stage == "challenge":
                result = challenge.run(catalog, args.workload or challenge.DEFAULT_WORKLOAD)
                if args.json:
                    output[stage] = reporting.challenge_record(result)
                else:
                    reporting.show_challenge(result, args.details)
            else:
                exercises = EXERCISES[stage].run(catalog)
                if args.json:
                    output[stage] = {
                        name: {
                            db: [reporting.plan_record(p) for p in plans]
                            for db, plans in cases.items()
                        }
                        for name, cases in exercises.items()
                    }
                else:
                    for name, cases in exercises.items():
                        reporting.show_plans(f"{stage.upper()}  {name}", cases, args.details)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    if args.json:
        print(json.dumps(output, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
