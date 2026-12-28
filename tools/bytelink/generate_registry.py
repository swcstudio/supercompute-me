#!/usr/bin/env python3
"""CognitiveOS <-> Quantum Rainforest byte-link registry generator.

Cosmo Logic Upgrade W5. Run ON Texas against the supercompute checkout
(read-only): for every linked file, the commitment is the SHA-256 over
git's STORED bytes for that path at HEAD (via `git cat-file`), read raw,
no normalisation — never the working-tree bytes, so an uncommitted edit
cannot silently enter the link. The set-level commitment is a Merkle
root DERIVED from the per-file hash set (leaves sorted by path), with
domain separation and path binding: a tree leaf is sha256 over a
tagged preimage binding the entry's path to its content hash, and an
internal node is sha256 over a differently tagged preimage of its two
children (odd leaf promoted unchanged). No file's leaf can therefore
equal an internal node, and the root cannot be reproduced by a crafted
file at any path (review F-1, PR #52).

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
exists in the tree but is not in the table, or vice versa. The table is
checked against an independently implemented (regex) enumeration of
the same scope, with explicit errors rather than asserts, so the check
still fires under `python -O`.

Usage: generate_registry.py <repo_path> <out_json>
"""
import hashlib, json, re, subprocess, sys

def git(repo, *args):
    return subprocess.run(["git", "-C", repo] + list(args),
                          capture_output=True, check=True).stdout

def main():
    if len(sys.argv) != 3:
        print("Usage: generate_registry.py <repo_path> <out_json>", file=sys.stderr)
        sys.exit(2)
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
        if p.startswith("000_foundations/") and p.endswith(".md") and len(p) > len("000_foundations/.md") and "/" not in p[len("000_foundations/"):]:
            return True
        if p.startswith("000_foundations/levels/"):
            rest = p[len("000_foundations/levels/"):]
            seg = rest[:-len("/LEVEL.json")] if rest.endswith("/LEVEL.json") else ""
            if seg and "/" not in seg:
                return True
        if p.startswith("000_foundations/meta/") and p.endswith(".json") and len(p) > len("000_foundations/meta/.json") and "/" not in p[len("000_foundations/meta/"):]:
            return True
        return False

    scoped = sorted(p for p in blobs if in_scope(p))
    if not scoped:
        raise SystemExit("listing-completeness FAILED: scoped set is empty; "
                         "wrong or renamed tree (refusing vacuous count=0 registry)")
    # Independent expected enumeration (regex, not in_scope) so a path
    # missed or wrongly included by in_scope is detected below.
    scope_patterns = [re.compile(p) for p in (
        r"CLAUDE\.md",
        r"000_foundations/FRAMEWORK\.json",
        r"000_foundations/[^/]+\.md",
        r"000_foundations/levels/[^/]+/LEVEL\.json",
        r"000_foundations/meta/[^/]+\.json",
    )]
    expected = sorted(p for p in blobs
                      if any(pat.fullmatch(p) for pat in scope_patterns))
    entries = []
    for p in scoped:
        raw = git(repo, "cat-file", "-p", blobs[p])
        entries.append({
            "path": p,
            "blob": blobs[p],
            "bytes": len(raw),
            "sha256": hashlib.sha256(raw).hexdigest(),
        })

    # Listing-completeness: table vs the independent expected
    # enumeration. Explicit raises, not asserts, so this fires under -O.
    table_paths = [e["path"] for e in entries]
    if len(set(table_paths)) != len(table_paths):
        raise SystemExit("listing-completeness FAILED: duplicate path")
    if table_paths != expected:
        missing = sorted(set(expected) - set(table_paths))
        extra = sorted(set(table_paths) - set(expected))
        raise SystemExit(f"listing-completeness FAILED: missing={missing} extra={extra}")

    # Merkle root derived from the hash set (path-sorted leaves), with
    # domain separation and path binding (review F-1 on PR #52): a
    # tree leaf is sha256 over a tagged preimage binding the entry's
    # path to its content hash, and an internal node is sha256 over a
    # differently tagged preimage of its two children — so no file's
    # leaf can ever equal an internal node, and a crafted file cannot
    # reproduce the root at any path.
    def tree_leaf(e):
        return hashlib.sha256(
            b"bytelink-leaf\x00" + e["path"].encode("utf-8", "surrogateescape")
            + b"\x00" + bytes.fromhex(e["sha256"])).digest()

    level = [tree_leaf(e) for e in entries]
    while len(level) > 1:
        nxt = []
        for i in range(0, len(level), 2):
            if i + 1 < len(level):
                nxt.append(hashlib.sha256(b"bytelink-node\x00" + level[i] + level[i + 1]).digest())
            else:
                nxt.append(level[i])
        level = nxt
    root = level[0].hex() if level else None

    doc = {
        "kind": "cognitiveos-qr-byte-link",
        "version": 2,
        "repo": "supercompute",
        "head": head,
        "leaf_rule": "entry sha256 = sha256 over git stored bytes (cat-file), raw, no normalisation; tree leaf = sha256(tag 'bytelink-leaf' + NUL + path + NUL + entry sha256 raw bytes) — path-bound, domain-separated",
        "merkle_rule": "tree leaves sorted by path; parent = sha256(tag 'bytelink-node' + NUL + left + right) over raw hash bytes; odd leaf promoted unchanged",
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
