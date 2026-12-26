"""wordtally FILE [--top N]"""

import argparse
from pathlib import Path

from wordtally import most_frequent


def main() -> None:
    parser = argparse.ArgumentParser(prog="wordtally", description="Print the most frequent words of a text file.")
    parser.add_argument("file", type=Path)
    parser.add_argument("--top", type=int, default=10, metavar="N", help="how many words to print (default: 10)")
    args = parser.parse_args()
    for word, count in most_frequent(args.file.read_text(encoding="utf-8"), args.top):
        print(f"{count:6} {word}")


if __name__ == "__main__":
    main()
