"""Offline GHCR retention tests. No cluster, registry or credentials needed."""

from datetime import datetime, timedelta, timezone
import unittest

from cleanup import plan


NOW = datetime(2026, 12, 26, tzinfo=timezone.utc)


def digest(n):
    return f"sha256:{n:064x}"


def version(n, *tags, days=30):
    return {"id": n, "name": digest(n), "created_at": (NOW - timedelta(days=days)).isoformat(),
            "metadata": {"container": {"tags": list(tags)}}}


class RetentionTests(unittest.TestCase):
    def setUp(self):
        # One release can have both a source tag and a unique CI tag.
        self.versions = [version(n, f"{n:040x}-123-1", f"v1.0.{n}", days=40-n)
                         for n in range(1, 10)]
        self.versions[-1]["metadata"]["container"]["tags"].append("stable")
        self.children = {}

    def candidates(self, *pins):
        def inspect(root):
            return {"schemaVersion": 2, "manifests": [
                {"digest": digest(c)} for c in self.children.get(root, [])]}
        return [v["id"] for v in plan(self.versions, set(map(digest, pins)), inspect, NOW)]

    def test_five_builds_live_rollback_and_protected_tags(self):
        self.versions[1]["metadata"]["container"]["tags"].append("keep-working")
        self.assertEqual(self.candidates(1, 3), [4])

    def test_collect_only_children_exclusive_to_expired_releases(self):
        self.children = {digest(1): [11, 12, 13], digest(9): [12]}
        self.versions.extend([version(11), version(12), version(13, days=1), version(14)])
        self.assertEqual(self.candidates(2, 3, 4), [1, 11])

    def test_recent_release_and_stable_survive_even_outside_top_five(self):
        self.versions[0]["metadata"]["container"]["tags"].append("stable")
        self.versions[-1]["metadata"]["container"]["tags"].remove("stable")
        for v in self.versions[3:]:
            v["created_at"] = NOW.isoformat()
        self.assertEqual(self.candidates(3), [2])

    def test_incomplete_inventory_fails_closed(self):
        with self.assertRaises(ValueError):
            self.candidates(99)
        self.versions.pop()
        with self.assertRaises(ValueError):
            self.candidates(1)


if __name__ == "__main__":
    unittest.main()
