#!/usr/bin/env python3
"""CognitiveOS <-> Quantum Rainforest byte-link registry generator.

Cosmo Logic Upgrade W5. Run ON Texas against the supercompute checkout
(read-only): for every linked file, the commitment is the SHA-256 over
git's STORED bytes for that path at HEAD (via `git cat-file`), read raw,
no normalisation — never the working-tree bytes, so an uncommitted edit
cannot silently enter the link. The set-level commitment is a Merkle
root DERIVED from the per-file hash set (leaves sorted by path; pairs
hashed as sha256(left||right) over raw hash bytes; odd leaf promoted).

Linked set (the link table's scope):
  - CLAUDE.md                      (CognitiveOS itself, repo root)
  - 000_foundations/FRAMEWORK.json
  - 000_foundations/*.md           (the flat information pages, incl.
                                    the 21 level pages)
  - 000_foundations/levels/*/LEVEL.json  (the structured sources the
                                    served pack is generated from)
  - 000_foundations/meta/*.json

Listing-completeness: the generator enumerates the tree from
`git ls-tree -r HEAD` and FAILS if any file matching the scope patterns
exists in the tree but is not in the table, or vice versa.

Usage: generate_registry.py <repo_path> <out_json>
"""
import hashlib, json, subprocess, sys

def git(repo, *args):
    return subprocess.run(["git", "-C", repo] + list(args),
                          capture_output=True, check=True).stdout

def main():
    repo, out = sys.argv[1], sys.argv[2]
    head = git(repo, "rev-parse", "HEAD").decode().strip()
    tree = git(repo, "ls-tree", "-r", "-z", "HEAD").decode("utf-8", "surrogateescape")
    blobs = {}  # path -> blob id
    for entry in tree.split("\0"):
        if not entry:
            continue
        meta, path = entry.split("\t", 1)
        mode, _typ, blob = meta.split()
        if _typ == "blob":
            blobs[path] = blob

    def in_scope(p):
        if p == "CLAUDE.md":
            return True
        if p == "000_foundations/FRAMEWORK.json":
            return True
        if p.startswith("000_foundations/") and p.endswith(".md") and "/" not in p[len("000_foundations/"):]:
            return True
        if p.startswith("000_foundations/levels/") and p.endswith("/LEVEL.json"):
            return True
        if p.startswith("000_foundations/meta/") and p.endswith(".json") and "/" not in p[len("000_foundations/meta/"):]:
            return True
        return False

    scoped = sorted(p for p in blobs if in_scope(p))
    entries = []
    for p in scoped:
        raw = git(repo, "cat-file", "-p", blobs[p])
        entries.append({
            "path": p,
            "blob": blobs[p],
            "bytes": len(raw),
            "sha256": hashlib.sha256(raw).hexdigest(),
        })

    # listing-completeness: every scoped tree path is in the table (by
    # construction) and the table names nothing outside the tree.
    table_paths = [e["path"] for e in entries]
    assert table_paths == scoped, "listing-completeness FAILED"
    assert len(set(table_paths)) == len(table_paths), "duplicate path"

    # Merkle root derived from the hash set (path-sorted leaves).
    level = [bytes.fromhex(e["sha256"]) for e in entries]
    while len(level) > 1:
        nxt = []
        for i in range(0, len(level), 2):
            if i + 1 < len(level):
                nxt.append(hashlib.sha256(level[i] + level[i + 1]).digest())
            else:
                nxt.append(level[i])
        level = nxt
    root = level[0].hex() if level else None

    doc = {
        "kind": "cognitiveos-qr-byte-link",
        "version": 1,
        "repo": "supercompute",
        "head": head,
        "leaf_rule": "sha256 over git stored bytes (cat-file), raw, no normalisation",
        "merkle_rule": "leaves sorted by path; parent = sha256(left||right) over raw hash bytes; odd leaf promoted unchanged",
        "count": len(entries),
        "merkle_root": root,
        "entries": entries,
    }
    with open(out, "w") as f:
        json.dump(doc, f, indent=1)
        f.write("\n")
    print(f"entries={len(entries)} head={head} merkle_root={root}")

if __name__ == "__main__":
    main()
