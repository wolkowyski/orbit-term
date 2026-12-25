"""The «editor» Git opens while a commit is renamed: it marks the commit in the list of the rebase and writes its new
message. Git starts it by itself, outside Orbit, so it imports nothing from it."""

import os
import shutil
import sys


def mark(lines, target):
    """The steps of the rebase, with the commit to rename as «reword» (or «-c», when it is a merge)."""
    for line in lines:
        parts = line.split()
        if len(parts) >= 2 and parts[0] == "pick" and target.startswith(parts[1]):
            line = line.replace("pick", "reword", 1)
        elif len(parts) >= 3 and parts[:2] == ["merge", "-C"] and target.startswith(parts[2]):
            line = line.replace("-C", "-c", 1)
        yield line


def main(path):
    if os.path.basename(path) != "git-rebase-todo":
        shutil.copyfile(os.environ["ORBIT_RENAME_MSG"], path)
        return
    with open(path, encoding="utf-8") as file:
        steps = file.read().splitlines(keepends=True)
    with open(path, "w", encoding="utf-8") as file:
        file.writelines(mark(steps, os.environ["ORBIT_RENAME_HASH"]))


if __name__ == "__main__":
    main(sys.argv[-1])
