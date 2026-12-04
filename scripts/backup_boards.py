"""Create a new consistent SQLite backup, including committed WAL contents."""
import argparse
from contextlib import closing
import os
from pathlib import Path
import sqlite3


def backup(source, destination):
    source, destination = Path(source).resolve(), Path(destination).resolve()
    if source == destination:
        raise ValueError('백업 경로는 원본 DB와 달라야 합니다.')
    # Read-only source opening cannot create a missing database.
    with closing(sqlite3.connect(source.as_uri()+'?mode=ro', uri=True)) as original:
        destination.parent.mkdir(parents=True, exist_ok=True)
        with destination.open('xb'):
            pass
        with closing(sqlite3.connect(destination)) as copied:
            original.backup(copied)
    return destination


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    default = Path(__file__).resolve().parents[1]/'backend/.runtime/idea-note.sqlite3'
    parser.add_argument('--source', type=Path, default=Path(os.getenv('BOARD_DB_PATH') or default))
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    print(backup(args.source, args.out))


if __name__ == '__main__':
    main()
