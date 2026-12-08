"""Offline SQLite BM25 control over the same editorial pools as the model study."""
import argparse
import json
import re
import sqlite3
import unicodedata
from pathlib import Path

POOLS = ("fixedLexicalTop4", "allReviewed")
HAN_RUN = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\U00020000-\U000323af]+")


def bigrams(text):
    # Encode only consecutive Han pairs as ASCII terms. This keeps all user
    # punctuation out of MATCH syntax and never makes bigrams across a break.
    return [
        word[i:i + 2].encode("utf-8").hex()
        for word in HAN_RUN.findall(unicodedata.normalize("NFKC", text))
        for i in range(len(word) - 1)
    ]


def rank_plan(plan):
    if not isinstance(plan, list) or not plan:
        raise ValueError("Invalid request plan")
    corpus = plan[0]["allReviewed"]
    documents = {doc["id"]: doc["text"] for doc in corpus}
    if len(documents) != len(corpus):
        raise ValueError("Duplicate evidence IDs")
    with sqlite3.connect(":memory:") as db:
        db.execute("CREATE VIRTUAL TABLE reviewed USING fts5(id UNINDEXED, tokens)")
        db.executemany("INSERT INTO reviewed VALUES (?, ?)", [
            (marker, " ".join(bigrams(text))) for marker, text in documents.items()
        ])
        output = []
        seen = set()
        for row in plan:
            if row["id"] in seen or row["allReviewed"] != corpus:
                raise ValueError("Duplicate row ID or changed reviewed corpus")
            seen.add(row["id"])
            terms = sorted(set(bigrams(row["query"])))
            # Use the same corpus-level document frequencies for both pools.
            # Within each pool, misses are ordered last, not counted as hits.
            scored = [
                marker for (marker,) in db.execute(
                    "SELECT id FROM reviewed WHERE reviewed MATCH ? ORDER BY bm25(reviewed), id",
                    (" OR ".join('"' + term + '"' for term in terms),),
                )
            ] if terms else []
            result = {"id": row["id"]}
            for pool in POOLS:
                members = {doc["id"] for doc in row[pool]}
                if len(members) != len(row[pool]) or any(
                    documents.get(doc["id"]) != doc["text"] for doc in row[pool]
                ):
                    raise ValueError("Duplicate or altered candidate")
                matches = [marker for marker in scored if marker in members]
                result[pool] = matches + sorted(members - set(matches))
                result[pool + "Matches"] = len(matches)
            output.append(result)
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    ranks = rank_plan(json.loads(args.plan.read_text("utf-8")))
    with args.out.open("x", encoding="utf-8") as handle:
        json.dump(ranks, handle, ensure_ascii=False)
        handle.write("\n")
