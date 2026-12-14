"""Content-bound reviewer evidence. Derived identifiers are never credentials."""

from bc_core import digest, identity


def _outcomes(checks):
    return [{key: row.get(key) for key in ("id", "snapshot", "status", "exit_code")} |
            {key: row[key] for key in ("case_sha256", "replay_of", "input_digest") if key in row}
            for row in checks]


def capture_identity(state):
    source = state["source"]
    if source["tree"] != state["original_snapshot"] or state["limitations"] != state["contract"].get("limitations", []):
        raise ValueError("Diff Diet source or limitations differ from the capture")
    # Local paths, elapsed times, tool output and optional analyses are not portable.
    return identity(dict(protocol=1, base=state["base"], index_snapshot=state["index_snapshot"],
                         source={key: source[key] for key in ("tree", "index", "branch", "head")},
                         contract=state["contract"], assets=state["asset_digests"],
                         baseline=_outcomes(state["baseline"])))


def gap(capture, tree, reason, requirements):
    fields = dict(snapshot=tree, reason=reason.strip(), requirements=sorted(set(requirements)))
    return dict(id=identity([capture, fields]), **fields)


def flag_gap(capture, flag):
    return gap(capture, flag["snapshot"], flag["reason"], [flag["requirement"]] if "requirement" in flag else [])


class Review:
    """Fold immutable events into the exact context reviewed before each operation."""

    def __init__(self, state):
        self.capture = self.context = capture_identity(state)
        self.revision = 0
        self.chosen = state["original_snapshot"]
        self.gaps = {}
        self.by_tree = {}
        self.distinguish_cases = state["schema_version"] >= 8
        self.outcomes = {}
        self.conflicts = {}
        self.observe(state["baseline"])

    def observe(self, checks):
        # A timeout or a skipped check says nothing about the behavioral result.
        for check in checks:
            if check["status"] not in ("passed", "failed"):
                continue
            tree, key = check["snapshot"], check["id"]
            # Older contracts and unbound command arguments cannot attest to
            # equivalent inputs. Keep the conservative conflict rule there.
            case = check.get("case_sha256") if self.distinguish_cases else None
            identity = (tree, key, case, check.get("input_digest") if case else None)
            first = self.outcomes.setdefault(identity, check["status"])
            if first != check["status"]:
                self.conflicts.setdefault(tree, set()).add(key)

    def conflict(self, tree):
        if tree in self.conflicts:
            return "Conflicting check results for this snapshot. Recapture with stable inputs. Checks: " + ", ".join(
                sorted(self.conflicts[tree]))
        return None

    def record(self, item):
        self.gaps[item["id"]] = item
        self.by_tree.setdefault(item["snapshot"], {})[item["reason"]] = None

    def advance(self, kind, event):
        if kind in ("proposal", "recheck"):
            event = dict(event, checks=_outcomes(event["checks"]))
        self.context = identity([self.context, kind, event, self.chosen])
        self.revision += 1

    def verify(self, record, row):
        if not isinstance(record, dict) or set(record) != {
                "parent_snapshot", "journal_revision", "patch_sha256", "review_context_sha256", "evidence"}:
            raise ValueError("invalid replacement review; refresh the review context and evidence")
        evidence = record["evidence"]
        if (not self.gaps or record["parent_snapshot"] != self.chosen or row["parent_snapshot"] != self.chosen
                or type(record["journal_revision"]) is not int or record["journal_revision"] != self.revision
                or record["review_context_sha256"] != self.context
                or record["patch_sha256"] != row["proposal"]["patch_sha256"]
                or not isinstance(evidence, dict) or evidence.keys() != self.gaps.keys()
                or not all(isinstance(note, str) and note.strip() for note in evidence.values())):
            raise ValueError("stale replacement review or missing evidence for recorded gaps")

    def preview(self, delta):
        patch_hash = digest(delta)
        result = dict(review_context_sha256=self.context, review_gaps=list(self.gaps.values()),
                      application_patch_sha256=patch_hash,
                      approval_sha256=identity([self.context, self.chosen, self.revision, patch_hash]))
        if self.conflicts:
            result["check_conflicts"] = {k: sorted(v) for k, v in self.conflicts.items()}
        return result
