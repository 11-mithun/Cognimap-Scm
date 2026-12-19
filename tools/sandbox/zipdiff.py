"""Compare two zip archives by CRC32 and size without extracting them.
Usage: python zipdiff.py OLD.zip NEW.zip
Prints added / removed / changed entries; exit code 1 when anything differs, 0 when identical."""
import sys
import zipfile


def entries(path):
    with zipfile.ZipFile(path) as z:
        return {i.filename: (i.CRC, i.file_size) for i in z.infolist() if not i.is_dir()}


def main(argv):
    if len(argv) != 3:
        print(__doc__)
        return 2
    a, b = entries(argv[1]), entries(argv[2])
    added = sorted(set(b) - set(a))
    removed = sorted(set(a) - set(b))
    changed = sorted(k for k in set(a) & set(b) if a[k] != b[k])
    for tag, names in (("added", added), ("removed", removed), ("changed", changed)):
        for n in names:
            print(f"{tag:8} {n}")
    same = len(set(a) & set(b)) - len(changed)
    print(f"{len(a)} -> {len(b)} entries: {len(added)} added, {len(removed)} removed, {len(changed)} changed, {same} identical")
    return 1 if (added or removed or changed) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
