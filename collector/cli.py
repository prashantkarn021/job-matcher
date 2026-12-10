"""Command line for collecting jobs:  python -m collector.cli [--full] [--if-needed]"""
import argparse


def main(argv=None):
    parser = argparse.ArgumentParser(description="Collect Greenhouse jobs into SQLite")
    parser.add_argument("--full", action="store_true",
                        help="re-process every job, even unchanged ones")
    parser.add_argument("--if-needed", action="store_true",
                        help="only collect when the data is older than 6 hours")
    args = parser.parse_args(argv)

    from bootstrap import build_collection_coordinator, load_company_boards   # the wiring lives there

    coordinator, repository = build_collection_coordinator()
    boards = load_company_boards()
    if args.if_needed and not coordinator.needs_refresh(boards):
        print("Data is fresh enough, nothing to do.")
    else:
        coordinator.collect_all(boards, full=args.full)
    print("available jobs in database:", repository.count_available())


if __name__ == "__main__":
    main()
