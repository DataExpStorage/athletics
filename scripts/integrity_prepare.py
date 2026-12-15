"""The mechanical part of the integrity stage: copy what the AIU tables already say into
data/integrity/cases.json, so the researcher only does what needs judgement.

  python scripts/integrity_prepare.py <week>

Reads the run's work list (pipeline/runs/<week>/worklist.json, part `integrity`) and:
- `changed`: sets the case's `status` and `final` from the AIU first-instance table and
  adds a history entry;
- `appealed`: sets the case's `appeal` from the pending-appeals row (filed, appellant,
  status; that table has no links), sets status "Under appeal", final false, and adds a
  history entry.
Both set `updated` and `checked` to today. New decisions, decided appeals and bans
reported in the news are left to the athletics-integrity skill: they need the decision
text read and a same-person judgement.

The changes are not accepted here: the integrity stage's gate and strict review judge
them with the rest of the stage's work. Prints what it did; exit 0, or 2 without a work list.
"""
import json
import os
import sys

import validate
import wa

CASES = os.path.join(wa.DATA, "integrity", "cases.json")
AIU_PAGES = {"changed": "https://www.athleticsintegrity.org/disciplinary-process/global-list-of-ineligible-persons",
             "appealed": "https://www.athleticsintegrity.org/disciplinary-process/pending-appeals/"}


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    path = os.path.join(wa.ROOT, "pipeline", "runs", sys.argv[1], "worklist.json")
    work = (wa.load_json(path) or {}).get("integrity")
    if work is None:
        print("No work list at %s: run python scripts/check_stage.py plan first." % path)
        return 2
    doc = wa.load_json(CASES) or {"cases": []}
    today = wa.today()
    done = 0
    for it in work.get("changed") or []:
        case = next((c for c in doc["cases"] if str(c.get("athleteId")) == str(it["athleteId"])
                     and c.get("decisionDate") == it.get("date")), None)
        if case is None or not it.get("status") or case.get("status") == it["status"]:
            continue
        old = case.get("status")
        case["status"] = it["status"]
        case["final"] = it["status"] in validate.FINAL_STATUSES
        case.setdefault("history", []).append({"date": today, "change": "AIU status: %s -> %s" % (old, it["status"]),
                                               "link": AIU_PAGES["changed"]})
        case["updated"] = case["checked"] = today
        print("changed   %s (%s): %s -> %s" % (case.get("name"), case.get("decisionDate"), old, it["status"]))
        done += 1
    for it in work.get("appealed") or []:
        cases = [c for c in doc["cases"] if str(c.get("athleteId")) == str(it["athleteId"])]
        case = cases[-1] if cases else None
        if case is None or case.get("appeal") or case.get("final"):
            continue
        case["appeal"] = {"filed": it.get("date"), "appellant": it.get("appellant"), "status": it.get("status") or "Pending"}
        case["status"] = "Under appeal"
        case["final"] = False
        case.setdefault("history", []).append({"date": today, "change": "Appeal filed by %s (%s); the disqualification "
                                               "stays in force while it runs" % (it.get("appellant"), it.get("date")),
                                               "link": AIU_PAGES["appealed"]})
        case["updated"] = case["checked"] = today
        print("appealed  %s (%s): appeal by %s filed %s" % (case.get("name"), case.get("decisionDate"),
                                                            it.get("appellant"), it.get("date")))
        done += 1
    if done:
        wa.save_json(CASES, doc)
    left = sum(len(work.get(k) or []) for k in ("new", "appeal_decided", "reported"))
    print("Integrity: %d case(s) updated from the AIU tables; %d item(s) left for the researcher." % (done, left))
    return 0


if __name__ == "__main__":
    sys.exit(main())
