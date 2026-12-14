"""Validate and replay Diff Diet decision journals without writing files."""

from bc_diet_review import Review, flag_gap, gap


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _strings(value):
    return isinstance(value, list) and all(_text(s) for s in value)


def _revision(state):
    return len(state["decisions"]) + len(state.get("flags", [])) + len(state.get("resolutions", [])) + len(state.get("rechecks", []))


class _UnverifiedAcceptance(ValueError):
    """An older session selected a tree despite a known gap."""


def _requirements(state):
    return state["contract"]["criteria"].keys() | state["contract"]["contracts"].keys()


def _coverage(state, rows):
    required = _requirements(state)
    covered = {req for row in rows if row["status"] == "passed" for req in row["covers"]}
    return sorted(required - covered)


def _review_flags(state):
    flags = state.get("flags", [])
    version = state.get("schema_version")
    if (type(version) is not int or version not in (1, 2, 3, 4, 5, 6, 7, 8) or not isinstance(flags, list)
            or (version >= 3 and "flags" not in state) or (version == 1 and "flags" in state) or (version == 2 and not flags)):
        raise ValueError("invalid Diff Diet flag history")
    by_attempt, seen = {}, set()
    previous = 0
    for flag in flags:
        if (not isinstance(flag, dict) or set(flag) - {"id", "snapshot", "after_attempt", "reason", "requirement", "candidate"}
                or ("candidate" in flag and (version < 5 or not _text(flag["candidate"])))
                or not {"snapshot", "after_attempt", "reason"} <= flag.keys()
                or ("requirement" in flag and (not _text(flag["requirement"]) or
                    flag["requirement"] not in _requirements(state)))):
            raise ValueError("invalid reviewer flag")
        index, tree, reason = flag["after_attempt"], flag["snapshot"], flag["reason"]
        if (type(index) is not int or not previous <= index <= len(state["decisions"])
                or not _text(tree) or not _text(reason) or reason != reason.strip() or (tree, reason, flag.get("requirement")) in seen):
            raise ValueError("invalid reviewer flag")
        by_attempt.setdefault(index, []).append(flag)
        seen.add((tree, reason, flag.get("requirement")))
        previous = index
    return by_attempt


def history(state, before=None, revision=None):
    """Yield batches in execution order, including selection checks between proposals."""
    events = iter(state.get("rechecks", []))
    event = next(events, None)
    for index in range((len(state["decisions"]) if before is None else before) + 1):
        while event is not None and event["after_attempt"] == index:
            if revision is not None and event["journal_revision"] >= revision:
                return
            yield event
            event = next(events, None)
        if index < len(state["decisions"]) and index != before:
            yield state["decisions"][index]


def input_key(row):
    return row["id"], row.get("case_sha256"), row.get("input_digest")


def required_inputs(state, earlier, *, final=False):
    # Legacy runs keep their original check schedule. Reassess their final selection too.
    if state["schema_version"] >= 7 or final:
        for row in state.get("baseline", []):
            if row.get("case_sha256") or (row["status"] == "failed" and row.get("input_digest")):
                yield row
    for decision in earlier:
        for row in decision["checks"]:
            case = row.get("case_sha256")
            if row["status"] == "failed" and (case or row.get("input_digest")):
                yield row
            elif case and (state["schema_version"] >= 8 or final):
                # A verification on a selected tree is a commitment, even
                # when it passed. Unfinished declared cases must be retried.
                if (row["status"] in ("timeout", "blocked") or "after_attempt" in decision
                        or decision.get("status") == "accepted" or decision.get("awaiting_review")):
                    yield row


def check_plan(state, earlier, current):
    checks = state["contract"]["checks"]
    by_id = {c["id"]: c for c in checks}
    for check in checks:
        yield check, None
    # The runner populates current while consuming this generator. During replay
    # only completed primary rows may suppress a redundant retained case.
    primary = {input_key(c) for c in current[:len(checks)] if c["status"] in ("passed", "failed")}
    seen = set()
    for row in required_inputs(state, earlier):
        case = row.get("case_sha256")
        # One replay per distinct set of case bytes. Unavailable external
        # fingerprints still fail the full input_key comparison in missing_inputs.
        key = (row["id"], case)
        if not case or key in seen:
            continue
        if state["schema_version"] >= 7 and input_key(row) in primary:
            continue
        seen.add(key)
        yield by_id[row["id"]], case


def missing_inputs(state, earlier, checks, *, final=False):
    verified = {input_key(c) for c in checks if c["status"] == "passed"}
    return any(input_key(c) not in verified for c in required_inputs(state, earlier, final=final))


def selection_gaps(state, review):
    reasons = list(review.by_tree.get(review.chosen, ()))
    if review.chosen == state["original_snapshot"]:
        return reasons
    if review.conflict(review.chosen):
        reasons.append(review.conflict(review.chosen))
    batches = list(history(state))
    chosen = [d for d in batches if d["snapshot"] == review.chosen and d["checks"]]
    if not chosen or missing_inputs(state, batches, chosen[-1]["checks"], final=True):
        reasons.append("Selection lacks a passing result for a required input. Recheck or recapture.")
    elif any(c["status"] != "passed" for c in chosen[-1]["checks"]):
        reasons.append("Selection recheck did not pass. Inspect its results before applying.")
    return reasons


def _verify_checks(state):
    """Reconstruct the check budget and coverage from the frozen command list."""
    expected = state["contract"]["checks"]
    if (not isinstance(expected, list) or len({spec["id"] for spec in expected}) != len(expected)
            or any(type(state[k]) is not int for k in ("checks_used", "max_checks", "max_attempts"))):
        raise ValueError("invalid Diff Diet checks or budgets")
    used = 0
    batches = [(state["baseline"], state["baseline_unverified"], None)]
    prior = []
    for decision in history(state):
        if decision["checks"] or "journal_revision" in decision or decision["status"] in ("accepted", "unverified"):
            batches.append((decision["checks"], decision.get("unverified"), prior.copy()))
        prior.append(decision)
    for rows, uncovered, earlier in batches:
        plan = ([(c, None) for c in expected] if earlier is None else list(check_plan(state, earlier, rows)))
        if len(rows) != len(plan):
            raise ValueError("incomplete check history for the frozen contract")
        for row, (spec, replay) in zip(rows, plan):
            if row.get("replay_of") != replay:
                raise ValueError("missing or reordered counterexample")
            if (row["status"] in ("passed", "failed")
                    or state["schema_version"] >= 8 and (row["status"] == "timeout" or "case_sha256" in row)):
                case = row.get("case_sha256")
                if (("case_file" in spec) != bool(case)
                        or (case and (len(case) != 64 or any(c not in "0123456789abcdef" for c in case)))
                        or (replay and case != replay)):
                    raise ValueError("invalid counterexample identity")
            if any(row.get(key) != spec[key] for key in ("id", "argv", "covers")):
                raise ValueError("check history differs from the frozen contract")
            status = row.get("status")
            if used == state["max_checks"]:
                if status != "blocked" or row.get("output") != "check budget exhausted":
                    raise ValueError("check history exceeds the check budget")
                continue
            used += 1
            if (status not in ("passed", "failed", "blocked", "timeout")
                    or (status in ("passed", "failed") and type(row.get("exit_code")) is not int)
                    or (status == "passed" and row.get("exit_code") != 0)
                    or (status == "failed" and not row.get("exit_code"))):
                raise ValueError("inconsistent check outcome")
        if uncovered != _coverage(state, rows):
            raise ValueError("check history differs from recorded coverage")
    if (used != state["checks_used"] or used > state["max_checks"]
            or len(state["decisions"]) > state["max_attempts"]):
        raise ValueError("inconsistent Diff Diet budget")


def _selectable(state, review, row):
    tree = row["snapshot"]
    return (tree and tree != review.chosen and row["parent_snapshot"] == review.chosen
            and tree not in review.by_tree and not state["limitations"] and not row.get("unverified")
            and row["proposal"]["verdict"] == "try" and row["checks"]
            and all(c["status"] == "passed" for c in row["checks"]))


def _pending(row, review):
    return (row and row["status"] == "unverified" and row.get("awaiting_review")
            and row["parent_snapshot"] == review.chosen and "resolution" not in row)


def _flag_target(review, flag, attempts):
    if "candidate" in flag:
        row = attempts.get(flag["candidate"])
        if not _pending(row, review) or row["snapshot"] != flag["snapshot"]:
            raise ValueError("flag requires the exact snapshot of a pending candidate for the current selection")
    elif flag["snapshot"] != review.chosen:
        raise ValueError("flag snapshot is not the current selection; inspect diet show before flagging")


def _resolve(state, review, event, attempts):
    if not isinstance(event, dict) or set(event) != {"candidate", "resolution"}:
        raise ValueError("invalid resolution event")
    row = attempts.get(event["candidate"])
    if row and review.conflict(row["snapshot"]):
        raise _UnverifiedAcceptance(review.conflict(row["snapshot"]))
    if not _pending(row, review) or not _selectable(state, review, row):
        raise ValueError("only a passing replacement awaiting review of the current parent can be resolved")
    if missing_inputs(state, history(state, len(attempts), review.revision), row["checks"]):
        raise _UnverifiedAcceptance("pending proposal has not passed a later failing input")
    review.verify(event["resolution"], row)
    review.chosen = row["snapshot"]
    review.advance("resolve", event)


def _decision(state, review, row, index):
    if not isinstance(row, dict) or row.get("status") not in ("accepted", "unverified", "rejected"):
        raise ValueError("unknown Diff Diet decision")
    if row.get("id") != f"candidate-{index + 1}":
        raise ValueError("invalid candidate sequence")
    tree, checks, proposal = row["snapshot"], row["checks"], row["proposal"]
    if (not isinstance(checks, list) or not isinstance(proposal, dict)
            or row["parent_snapshot"] != review.chosen or (tree is not None and not _text(tree))
            or any(not isinstance(c, dict) or c.get("snapshot") != tree for c in checks)):
        raise ValueError("Diff Diet decision or check refers to a different candidate")
    declared, requirements = proposal.get("limitations", []), proposal["requirements"]
    if (not _strings(declared) or not _strings(requirements) or not requirements
            or not set(requirements) <= _requirements(state)):
        raise ValueError("invalid proposal limitations or requirements in Diff Diet journal")
    if "resolution" in row:
        if "review_context_sha256" not in row["resolution"] and state["schema_version"] < 4:
            raise _UnverifiedAcceptance("legacy review has unresolved limitations; recapture and review again")
        review.verify(row["resolution"], row)
    # Even a rejection before checks can identify a real gap. A later proposal
    # cannot evade it by omitting a requirement from its own description.
    if tree:
        for reason in declared:
            review.record(gap(review.capture, tree, reason, requirements))
    review.observe(checks)
    if (row["status"] == "accepted" or row.get("awaiting_review")) and missing_inputs(state, history(state, index), checks):
        raise _UnverifiedAcceptance("incomplete replay: previous failing input has not passed")
    if row["status"] == "accepted":
        if review.conflict(tree):
            raise _UnverifiedAcceptance(review.conflict(tree))
        if (review.gaps and "resolution" not in row) or tree in review.by_tree or state["limitations"]:
            raise _UnverifiedAcceptance("accepted candidate has unresolved limitations; review again")
        if not _selectable(state, review, row):
            raise ValueError("accepted candidate has no complete passing checks")
        review.chosen = tree
    elif row.get("awaiting_review") and (row["status"] != "unverified" or not review.gaps
                                         or not _selectable(state, review, row) or "resolution" in row):
        raise ValueError("invalid pending replacement")
    review.advance("proposal", row)


def _replay_journal(state):
    """Replay selections, gaps and late confirmations in their original order."""
    if (not _text(state["original_snapshot"]) or not isinstance(state.get("decisions"), list)
            or not isinstance(state.get("baseline"), list)):
        raise ValueError("invalid Diff Diet journal")
    review = Review(state)
    if any(not isinstance(c, dict) or c.get("snapshot") != review.chosen for c in state["baseline"]):
        raise ValueError("Diff Diet baseline belongs to another original")
    flags = _review_flags(state)
    events = state.get("resolutions", [])
    if not isinstance(events, list) or ("resolutions" in state) != (state["schema_version"] >= 4):
        raise ValueError("invalid late review history")
    attempts = {}
    rechecks = state.get("rechecks", [])
    if not isinstance(rechecks, list) or (rechecks and state["schema_version"] < 7):
        raise ValueError("invalid recheck history")
    remaining = iter(rechecks)
    retry = next(remaining, None)
    pending = iter(events)
    event = next(pending, None)
    for index in range(len(state["decisions"]) + 1):
        # A flag and a confirmation may both follow the same proposal.
        for flag in [*flags.get(index, ()), None]:
            while True:
                if retry is not None and retry["journal_revision"] == review.revision:
                    if (retry["after_attempt"] != index or retry["snapshot"] != review.chosen
                            or review.chosen == state["original_snapshot"]
                            or any(c["snapshot"] != review.chosen for c in retry["checks"])):
                        raise ValueError("recheck does not match the selection")
                    review.observe(retry["checks"])
                    review.advance("recheck", retry)
                    retry = next(remaining, None)
                elif event is not None and event["resolution"]["journal_revision"] == review.revision:
                    _resolve(state, review, event, attempts)
                    event = next(pending, None)
                else:
                    break
            if flag is not None:
                item = flag_gap(review.capture, flag)
                _flag_target(review, flag, attempts)
                if state["schema_version"] >= 4 and flag.get("id") != item["id"]:
                    raise ValueError("reviewer flag differs from its recorded identity or selection")
                review.record(item)
                review.advance("flag", dict(item, candidate=flag["candidate"]) if "candidate" in flag else item)
        if index < len(state["decisions"]):
            row = state["decisions"][index]
            _decision(state, review, row, index)
            attempts[row["id"]] = row
    if review.revision != _revision(state):
        raise ValueError("stale or misplaced resolution in Diff Diet journal")
    if review.chosen != state["selected_snapshot"]:
        raise ValueError("Diff Diet selected snapshot differs from its decision journal")
    _verify_checks(state)
    return review


def validate_journal(state):
    """Require a valid final selection for application and review reports."""
    review = _replay_journal(state)
    reasons = selection_gaps(state, review)
    if reasons:
        raise ValueError("selected candidate has unresolved limitations; " + " / ".join(reasons))
    if "journal_revision" in state:
        if type(state["journal_revision"]) is not int or state["journal_revision"] != review.revision:
            raise ValueError("Diff Diet journal revision mismatch")
        expected = "original" if review.chosen == state["original_snapshot"] else "accepted"
        if state.get("selection_status") != expected or state.get("selection_gaps") != []:
            raise ValueError("Diff Diet export differs from its decision journal")
        if state["schema_version"] >= 4 or "approval_sha256" in state:
            if state.get("application_lossy"):
                # An offline text rendering cannot reconstruct non-UTF-8 bytes.
                delta = bytes.fromhex(state["application_hex"])
                if delta.decode(errors="replace") != state["application_patch"]:
                    raise ValueError("inconsistent application patch")
            else:
                delta = state["application_patch"].encode()
            preview = review.preview(delta)
            if (state.get("check_conflicts") != preview.get("check_conflicts")
                    or any(state.get(key) != val for key, val in preview.items())):
                raise ValueError("Diff Diet approval differs from its decision journal")
    return review
