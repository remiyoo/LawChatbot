"""Prepare data only from the locally staged source files."""

from legalrag.data.parse_corpus import prepare_dataset


def main() -> None:
    summary = prepare_dataset()
    print(summary)


if __name__ == "__main__":
    main()
