"""The verb surface the ``crucible`` skill documents, and the release runs ``git-workflow`` files
(CR-MDB-057 §S5; DN-multi-harness-deploy-model §D21).

Crucible 0.3.0 put new verbs and flags on all five installed clients: ``--cycle``/``--release`` on
the run verbs, ``history``, ``landings``, ``project-meta``, ``cr-plan --points``, the recorded
``cycle-add`` insert, ``cycle-skip``, ``gate-respond`` and the gate run's own board identity. The
skill's per-stack table and verb sections say so, with the exceptions the installed ``--help``
shows named: ``--log`` is absent on ``pre-merge-gate`` for the arduino, mvn and rust clients.
Contract: ``docs/changes/CR-MDB-057-crucible-0-3-0-doc-sync.md`` §S5.

MIGRATED at CR-MDB-108 §S5/§S9 (the 0.5.0 clients): the installed rust ``regression`` takes
``--cycle`` and ``--log``, so the 0.4.0 exceptions are reversed — the skill no longer states that
rust ``regression`` takes no ``--cycle`` or lacks ``--log`` (:data:`RETIRED_STATEMENTS`), and the
``--log`` statement names ``pre-merge-gate`` on the arduino, mvn and rust clients alone. What
the skill now says of rust ``regression`` is prose, reviewed, not tested (CR-MDB-108 AC5; PRD D6).

Class map:

- ``CrucibleSkillVerbSurfaceTest`` — §S5/AC: every statement in ``VERB_SURFACE_STATEMENTS`` is made
  by one unit (a paragraph, a bullet with its continuation lines, a table row) of the ``crucible``
  skill; no "clientless stack" clause or "documented urllib procedure" remains. The detector is
  proven both ways on a synthetic skill.
- ``GitWorkflowReleaseRunsTest`` — §S5/AC: ``git-workflow`` § Releases files the release's
  ``regression`` and ``pre-merge-gate`` verification runs with ``--release <label>``.

What this module does not do: it reads no client and checks no flag against a client's ``--help``.
That check is the extended ``test_client_examples_use_verbs_the_released_clients_expose``
(``tests/test_skill_bundle_guards.py``, §S7), so there is one gate for it, not two. The
``project-meta`` paragraph (§S3) is gated by ``CrucibleSkillProjectMetaTest``
(``tests/test_crucible_project_config.py``) and the gate's ``[gate] skip`` declaration (§S2) by
``tests/test_client_verb_sweep.py``; neither is repeated here.

Stdlib only.
"""

import re
import unittest
from pathlib import Path

from tests._helpers import md_section
from tests.test_board_holds_the_queue import norm_units

REPO_ROOT = Path(__file__).resolve().parent.parent
CRUCIBLE_SKILL = REPO_ROOT / "skills-src" / "crucible" / "SKILL.md"
GIT_WORKFLOW_SKILL = REPO_ROOT / "skills-src" / "git-workflow" / "SKILL.md"

#: The run verbs §S5 names: ``test``, the tier verbs, ``regression`` and ``pre-merge-gate``.
RUN_VERBS = ("test", "unit", "module", "integration", "e2e", "bdd", "regression",
             "pre-merge-gate")


def _word(token: str) -> str:
    """``token`` as a whole verb or flag: not part of a longer hyphenated word."""
    return r"(?<![\w-])" + re.escape(token) + r"(?![\w-])"


#: §S5: what the ``crucible`` skill states, on normalised text (backticks and emphasis dropped,
#: lower-cased). Each entry is ``(what, regexes)``; one unit must match every regex of an entry.
VERB_SURFACE_STATEMENTS = (
    ("the run verbs take --cycle and --release, not auto-ingest",
     (_word("--cycle"), _word("--release"), *(_word(v) for v in RUN_VERBS),
      r"\b(?:not|except|excluding|never|nor)\b[^.;]{0,30}auto-ingest"
      r"|auto-ingest[^.;]{0,60}\b(?:not|never|no|neither)\b")),
    ("--release files the run as release verification",
     (_word("--release"), r"\brelease verification\b")),
    ("--release is never given beside --cycle",
     (_word("--release"),
      r"\b(?:never|not)\b[^.;]{0,30}\b(?:beside|with|alongside|together with)\b[^.;]{0,10}"
      + _word("--cycle"))),
    ("history lists releases that shipped or have a completed CR; planned ones are read with "
     "queue --fields release,seq,points,dependsOn",
     (_word("history"), r"\bshipped\b", r"\bcompleted cr\b",
      r"queue --fields release,\s?seq,\s?points,\s?dependson\b")),
    ("queue --full shows every column, including warning",
     (r"queue --full\b", r"\bwarning\b")),
    ("status shows the work in flight (status contract 3.0.0)",
     (_word("status"), r"\bwork in flight\b", r"\b3\.0\.0\b")),
    ("landings lists each closed CR's merge commit",
     (_word("landings"), r"\bmerge commits?\b")),
    ("cr-plan --points takes the scale 1, 2, 3, 5, 8, 13",
     (_word("cr-plan"), _word("--points"), r"\b1,\s?2,\s?3,\s?5,\s?8,\s?13\b")),
    ("re-sending a CR's title, release and wave with --points changes only its points",
     (_word("--points"), r"\bonly (?:its|the) points\b")),
    ("cycle-add: a fix append needs nothing more; --before or another kind is a recorded plan "
     "change needing --reason, --cause (spec-design or gap-analysis) and --spec-ref",
     (_word("cycle-add"), r"\bfix\b[^.;]{0,20}\bappend", _word("--before"), _word("--reason"),
      _word("--cause"), r"\bspec-design\b", r"\bgap-analysis\b", _word("--spec-ref"),
      r"\brecorded plan change\b")),
    ("cycle-skip takes the same three flags and is recorded as a failure",
     (_word("cycle-skip"),
      r"--reason[^.;]{0,40}--cause[^.;]{0,40}--spec-ref|\bsame three flags\b",
      r"\brecorded as a failure\b")),
    ("gate-run gives each run its own board identity <caller>·gate·<run>, removed when the run "
     "ends; the decision stays the caller's",
     (_word("gate-run"), r"·gate·", r"\bremoved when\b", r"\bcaller'?s\b")),
    ("gate-respond answers with --action approve|fix|skip, recorded even when the wait elapses, "
     "and has no --release",
     (_word("gate-respond"), _word("--action"), r"\bapprove\b", r"\bfix\b", r"\bskip\b",
      r"\beven when the wait elapses\b",
      r"\bno " + _word("--release") + r"|\b(?:not|never) (?:take|takes|accept|accepts) "
      + _word("--release") + r"|\bwithout " + _word("--release"))),
    ("after an elapsed wait, check status and reattach with gate-run --intent <goal>",
     (r"\breattach", r"gate-run --intent\b", _word("status"))),
    # MIGRATED at CR-MDB-072 (§S2): "never through | head" widens to the rule — the client's
    # envelope, in the file or on stdout, is read whole, never filtered.
    ("client output goes to a file: --log where the verb takes it, a redirect otherwise; the "
     "client's envelope, in the file or on stdout, is read whole, never filtered",
     (_word("--log"), r"\bredirect", r"\benvelope\b", r"\bstdout\b",
      r"\bread(?: \S+){0,3} whole\b", r"\b(?:never|not)\b[^.;]{0,40}\bfilter")),
    # MIGRATED at CR-MDB-108 §S5/§S9: was "--log is absent on rust regression and on
    # pre-merge-gate for arduino, mvn and rust"; the 0.5.0 rust regression takes --log.
    ("--log is absent on pre-merge-gate for arduino, mvn and rust",
     (_word("--log"), r"\b(?:no|not|absent|lacks?|without)\b", _word("pre-merge-gate"),
      r"\barduino\b", r"\b(?:mvn|java)\b", r"\brust\b")),
    ("history, landings, project-meta, cycle-skip and gate-respond are on all five clients",
     (r"\ball five\b|\bevery client\b|\bfleet-wide\b", _word("history"), _word("landings"),
      _word("project-meta"), _word("cycle-skip"), _word("gate-respond"))),
)

#: §S5: what no longer appears — every stack has a client.
RETIRED_CLAUSES = (
    ("a clientless-stack clause", re.compile(r"\bclient-?less\b", re.I)),
    ("the documented urllib procedure", re.compile(r"\burllib procedure\b", re.I)),
)

_RUST_REGRESSION = r"\brust\b(?: client'?s)?\s+" + _word("regression")

#: CR-MDB-108 §S5/§S9 — the 0.4.0 exceptions the 0.5.0 clients retire, REVERSED from CR-MDB-057
#: §S5's statements: one unit (normalised) matching the regex is a finding.
RETIRED_STATEMENTS = (
    # REVERSED: was the statement "the exception: rust regression takes no --cycle".
    ("the 0.4.0 exception that rust regression takes no --cycle",
     re.compile(r"\brust\b[^.;]{0,80}" + _word("regression")
                + r"[^.;]{0,80}\b(?:no|not|without|lacks?)\b[^.;]{0,20}" + _word("--cycle"))),
    # REVERSED: was the rust-regression half of "--log is absent on rust regression and …".
    ("the 0.4.0 exception that rust regression lacks --log",
     re.compile(_word("--log") + r"[^.;]{0,20}\b(?:absent|missing|unavailable)\b[^.;]{0,40}"
                + _RUST_REGRESSION
                + r"|" + _RUST_REGRESSION + r"[^.;]{0,40}\b(?:no|not|without|lacks?)\b[^.;]{0,20}"
                + _word("--log"))),
)


def verb_surface_findings(text: str) -> list[str]:
    """What ``text`` (the ``crucible`` skill) lacks of §S5's statements, and the retired clauses it
    still carries."""
    found = norm_units(text)
    out = [f"the skill does not state that {what}" for what, rxs in VERB_SURFACE_STATEMENTS
           if not any(all(re.search(rx, u) for rx in rxs) for u in found)]
    out += [f"the skill still carries {what}" for what, rx in RETIRED_CLAUSES if rx.search(text)]
    out += [f"the skill still carries {what}" for what, rx in RETIRED_STATEMENTS
            if any(rx.search(u) for u in found)]
    return out


#: A synthetic skill making every statement once, one bullet each — the passing shape.
# MIGRATED at CR-MDB-072 (§S2): the client-output bullet reads the envelope whole, never filtered.
GOOD_SKILL = """# Crucible

## Verbs on all five clients

- The run verbs `test`, `unit`, `module`, `integration`, `e2e`, `bdd`, `regression` and
  `pre-merge-gate` take `--cycle` and `--release <label>`; not `auto-ingest`.
- `--release <label>` files the run as release verification under a declared release.
- `--release` is never given beside `--cycle`.
- `history` lists past releases: one appears once it has shipped or has a completed CR, so read
  planned ones with `queue --fields release,seq,points,dependsOn`.
- `queue --full` shows every column, including `warning`.
- `status` shows the work in flight (status contract 3.0.0).
- `landings` lists each closed CR's merge commit.
- `cr-plan --points` takes a score on the scale 1, 2, 3, 5, 8, 13.
- Re-sending a CR's title, release and wave with `--points` changes only its points.
- `cycle-add`: a `fix` append needs nothing more; a `--before <cycle id>` insert or any other kind
  is a recorded plan change needing `--reason`, `--cause` (`spec-design` or `gap-analysis`) and
  `--spec-ref`.
- `cycle-skip <cycle id>` takes the same three flags; a skipped cycle is recorded as a failure.
- `gate-run` gives each run its own board identity, `<caller>·gate·<run>`, removed when the run
  ends; the decision stays the caller's.
- `gate-respond` answers a held step with `--action approve|fix|skip`; a decision the tool accepted
  is recorded even when the wait elapses. It has no `--release`.
- After a wait that elapsed mid-step, check `status` and reattach with `gate-run --intent <goal>`.
- Client output goes to a file — `--log <path>` where the verb takes it, a redirect otherwise —
  and the client's envelope, in the file or on stdout, is read whole, never filtered.
- `--log` is absent on `pre-merge-gate` for the arduino, mvn and rust
  clients.
- `history`, `landings`, `project-meta`, `cycle-skip` and `gate-respond` are on all five clients.
"""

#: For each statement, a cut that removes it from ``GOOD_SKILL`` and nothing else.
GOOD_SKILL_CUTS = (
    ("; not `auto-ingest`", "the run verbs take --cycle and --release"),
    ("files the run as release verification", "release verification"),
    ("is never given beside `--cycle`", "never given beside --cycle"),
    (" or has a completed CR", "history lists releases"),
    ("including `warning`", "queue --full"),
    ("the work in flight", "status shows the work in flight"),
    ("merge commit.", "landings lists"),
    ("1, 2, 3, 5, 8, 13", "cr-plan --points takes the scale"),
    ("changes only its points", "changes only its points"),
    ("is a recorded plan change", "cycle-add"),
    ("is recorded as a failure", "cycle-skip"),
    ("`<caller>·gate·<run>`, ", "gate-run gives each run"),
    (" It has no `--release`.", "gate-respond answers"),
    ("reattach with", "reattach"),
    # MIGRATED at CR-MDB-072 (§S2): "a redirect otherwise" survives the widened bullet.
    ("a redirect otherwise", "client output goes to a file"),
    ("on `pre-merge-gate` for the arduino, mvn and rust\n  clients", "--log is absent"),
    ("are on all five clients", "on all five clients"),
)


class CrucibleSkillVerbSurfaceTest(unittest.TestCase):
    """§S5/AC — the ``crucible`` skill's verb sections name the 0.3.0 surface on all five clients,
    with the installed ``--help``'s exceptions."""

    def test_the_crucible_skill_documents_the_0_3_0_verb_surface(self):
        self.assertEqual(verb_surface_findings(CRUCIBLE_SKILL.read_text(encoding="utf-8")), [])

    def test_the_verb_surface_detector_passes_the_good_shape(self):
        self.assertEqual(verb_surface_findings(GOOD_SKILL), [])

    def test_the_verb_surface_detector_bites_on_each_missing_statement(self):
        self.assertEqual(len(GOOD_SKILL_CUTS), len(VERB_SURFACE_STATEMENTS),
                         "one cut per statement")
        for cut, missing in GOOD_SKILL_CUTS:
            with self.subTest(cut=cut):
                self.assertIn(cut, GOOD_SKILL)
                found = verb_surface_findings(GOOD_SKILL.replace(cut, " "))
                self.assertEqual(len(found), 1, found)
                self.assertIn(missing, found[0])

    def test_the_verb_surface_detector_bites_on_a_retired_clause(self):
        for clause in ("on a clientless stack, the documented urllib procedure",):
            with self.subTest(clause=clause):
                found = verb_surface_findings(GOOD_SKILL + f"\nUse the client (or, {clause}).\n")
                self.assertEqual(sorted(found), [
                    "the skill still carries a clientless-stack clause",
                    "the skill still carries the documented urllib procedure"])

    def test_the_verb_surface_detector_bites_on_each_retired_0_4_0_rust_exception(self):
        """CR-MDB-108 §S5/§S9: the 0.4.0 wording of each rust `regression` exception, as the
        skill carried it, is a finding alone; a `--log` statement naming only `pre-merge-gate` is
        not."""
        cases = (
            ("- **The exception:** the rust client's `regression` takes no `--cycle` — bind the "
             "rust\n  regression run at registration instead.\n",
             "the 0.4.0 exception that rust regression takes no --cycle"),
            ("- The exception: rust `regression` takes no `--cycle`.\n",
             "the 0.4.0 exception that rust regression takes no --cycle"),
            ("- **Where `--log` is absent:** the rust client's `regression`, and `pre-merge-gate` "
             "on the\n  arduino, mvn and rust clients — redirect their output to a file instead.\n",
             "the 0.4.0 exception that rust regression lacks --log"),
            ("- `--log` is absent on rust `regression`.\n",
             "the 0.4.0 exception that rust regression lacks --log"),
            ("- The rust `regression` takes no `--log`.\n",
             "the 0.4.0 exception that rust regression lacks --log"),
        )
        for old, what in cases:
            with self.subTest(old=old[:60]):
                self.assertEqual(verb_surface_findings(GOOD_SKILL + old),
                                 [f"the skill still carries {what}"])
        spared = ("- **Where `--log` is absent:** `pre-merge-gate` on the arduino, mvn and rust "
                  "clients — redirect their output to a file instead.\n"
                  "- The rust `regression` takes `--cycle` and `--log`, like every run verb.\n")
        self.assertEqual(verb_surface_findings(GOOD_SKILL + spared), [])

    def test_a_run_verb_statement_that_includes_auto_ingest_bites(self):
        text = GOOD_SKILL.replace("; not `auto-ingest`", " and `auto-ingest`")
        self.assertEqual(len(verb_surface_findings(text)), 1)


#: §S5: the release's verification runs, filed under the release (normalised text).
RELEASE_RUN_STATEMENT = (_word("regression"), _word("pre-merge-gate"), _word("--release"))


def release_run_findings(text: str) -> list[str]:
    """What ``text`` (the ``git-workflow`` skill) lacks: a unit of § Releases filing the
    ``regression`` and ``pre-merge-gate`` verification runs with ``--release <label>``."""
    section = md_section(text, "## Releases")
    if not section:
        return ["there is no § Releases"]
    if any(all(re.search(rx, u) for rx in RELEASE_RUN_STATEMENT) for u in norm_units(section)):
        return []
    return ["§ Releases does not file regression and pre-merge-gate with --release <label>"]


class GitWorkflowReleaseRunsTest(unittest.TestCase):
    """§S5/AC — ``git-workflow`` § Releases files the release verification runs under the
    release."""

    def test_releases_files_regression_and_pre_merge_gate_with_release(self):
        self.assertEqual(release_run_findings(GIT_WORKFLOW_SKILL.read_text(encoding="utf-8")), [])

    def test_the_release_run_detector_both_ways(self):
        good = ("# Git\n\n## Releases (NON-NEGOTIABLE)\n\n- The release's verification runs, "
                "`regression` and `pre-merge-gate`, are filed with `--release <label>`.\n\n"
                "## Next\n")
        self.assertEqual(release_run_findings(good), [])
        for cut in ("`regression` and ", "`pre-merge-gate`, ", " with `--release <label>`"):
            with self.subTest(cut=cut):
                self.assertEqual(len(release_run_findings(good.replace(cut, " "))), 1)
        outside = good.replace("## Releases (NON-NEGOTIABLE)\n\n- The", "## Releases\n\nx\n\n## Other\n\n- The")
        self.assertEqual(len(release_run_findings(outside)), 1,
                         "the statement counts only inside § Releases")


# ------------------------------------------------- a gate run stuck in review (CR-MDB-095 §S3.6) ----

#: CR-MDB-095 §S3.6 (AC7) — the symptom, on normalised text: a run stuck in ``review`` whose step
#: log, ``review.log``, says "pi missing output tool". All in ONE unit.
STUCK_REVIEW_SYMPTOM = (r"\bstuck\b", r"\breview\b", r"review\.log\b", r"pi missing output tool")
#: What the symptom's unit tells the orchestrator to do, each ``(fault, regexes)``.
STUCK_REVIEW_ACTIONS = (
    ("the stuck-review unit does not cancel the run with `no-mistakes axi abort`",
     (r"no-mistakes axi abort\b",)),
    ("the stuck-review unit does not say never the Crucible client's `abort`",
     (r"\b(?:never|not)\b[^.;]{0,40}\bclient'?s? abort\b",)),
    ("the stuck-review unit does not apply the remedy (allowing `no_mistakes_output`)",
     (r"\bremed(?:y|iation)\b|\ballow\b",)),
    ("the stuck-review unit does not start the run again rather than reattaching",
     (r"\bagain\b|\brestart|\bre-?runs?\b|\bnew run\b",
      r"\b(?:rather than|instead of|not|never|no)\b[^.;]{0,20}\breattach")),
)
STUCK_REVIEW_NO_SYMPTOM = ("the skill does not name a gate run stuck in `review` whose review.log "
                           "says \"pi missing output tool\"")
STUCK_REVIEW_NO_EXCEPTION = "no unit makes the stuck-review run the reattach rule's exception"


def stuck_review_findings(text: str) -> list[str]:
    """CR-MDB-095 §S3.6: one unit of ``text`` (the ``crucible`` skill) names the stuck-review
    symptom and, in it, ``no-mistakes axi abort`` (never the client's ``abort``), the
    ``no_mistakes_output`` remedy and a new run rather than reattaching; some unit makes it the
    reattach rule's exception. The general reattach rule is :data:`VERB_SURFACE_STATEMENTS`'."""
    found = norm_units(text)
    symptom = [u for u in found if all(re.search(rx, u) for rx in STUCK_REVIEW_SYMPTOM)]
    out = []
    if not symptom:
        out.append(STUCK_REVIEW_NO_SYMPTOM)
    else:
        out += [fault for fault, rxs in STUCK_REVIEW_ACTIONS
                if not any(all(re.search(rx, u) for rx in rxs) for u in symptom)]
    if not any(re.search(r"\breattach", u) and re.search(r"\bexcept|\bexception\b|\bunless\b", u)
               for u in found):
        out.append(STUCK_REVIEW_NO_EXCEPTION)
    return out


#: The passing shape: the general rule, with the stuck-review run as its exception.
GOOD_STUCK_REVIEW = (
    "- After a wait that elapsed mid-step, check `status` and reattach with "
    "`gate-run --intent <goal>`, except for a run stuck in `review` (below).\n"
    "- A run stuck in `review`, whose step log (`~/.no-mistakes/logs/<run>/review.log`) says "
    "\"pi missing output tool\", is the refused `no_mistakes_output` call: cancel it with "
    "`no-mistakes axi abort` (never the Crucible client's `abort`, which aborts the open CR "
    "plan), apply the `no-mistakes-output` remedy and start the run again, rather than "
    "reattaching.\n")


class CrucibleSkillStuckReviewGateTest(unittest.TestCase):
    """CR-MDB-095 §S3.6 (AC7's skill text; §S4.10) — at ``gate-run`` the ``crucible`` skill names
    the stuck-review symptom and ``no-mistakes axi abort``, never the client's ``abort``; the
    general reattach rule stays, with this as its exception."""

    def test_the_crucible_skill_names_the_stuck_review_symptom_and_its_cancel(self):
        self.assertEqual(stuck_review_findings(CRUCIBLE_SKILL.read_text(encoding="utf-8")), [])

    def test_the_general_reattach_rule_stays_beside_it(self):
        """Guards text already true: the reattach statement is still made."""
        found = verb_surface_findings(CRUCIBLE_SKILL.read_text(encoding="utf-8"))
        self.assertNotIn("the skill does not state that after an elapsed wait, check status and "
                         "reattach with gate-run --intent <goal>", found)

    def test_the_detector_passes_the_good_shape(self):
        self.assertEqual(stuck_review_findings(GOOD_STUCK_REVIEW), [])
        self.assertEqual(verb_surface_findings(GOOD_SKILL), [],
                         "the general reattach statement is GOOD_SKILL's")

    def test_the_detector_bites_on_each_missing_fact(self):
        cases = (
            ("says \"pi missing output tool\"", "says something", [STUCK_REVIEW_NO_SYMPTOM]),
            ("`no-mistakes axi abort` (", "the abort verb (", [STUCK_REVIEW_ACTIONS[0][0]]),
            ("(never the Crucible client's `abort`, which", "(which",
             [STUCK_REVIEW_ACTIONS[1][0]]),
            ("apply the `no-mistakes-output` remedy and ", "", [STUCK_REVIEW_ACTIONS[2][0]]),
            (", rather than reattaching", "", [STUCK_REVIEW_ACTIONS[3][0]]),
            (", except for a run stuck in `review` (below)", "", [STUCK_REVIEW_NO_EXCEPTION]),
        )
        for old, new, expected in cases:
            with self.subTest(cut=old):
                self.assertIn(old, GOOD_STUCK_REVIEW, "precondition: the fixture carries it")
                self.assertEqual(stuck_review_findings(GOOD_STUCK_REVIEW.replace(old, new, 1)),
                                 expected)

    def test_the_client_abort_alone_is_not_the_cancel(self):
        """Naming only the client's ``abort`` as the cancel is reported."""
        wrong = GOOD_STUCK_REVIEW.replace(
            "`no-mistakes axi abort` (never the Crucible client's `abort`, which aborts the open "
            "CR plan)", "the client's `abort`")
        self.assertEqual(stuck_review_findings(wrong),
                         [STUCK_REVIEW_ACTIONS[0][0], STUCK_REVIEW_ACTIONS[1][0]])

    def test_the_symptom_split_from_its_actions_is_reported(self):
        """The facts are judged in ONE unit: the actions in another bullet do not count."""
        split = GOOD_STUCK_REVIEW.replace(" is the refused `no_mistakes_output` call: cancel",
                                          " is the refused call.\n- Cancel")
        self.assertEqual(len(stuck_review_findings(split)), 4, stuck_review_findings(split))


if __name__ == "__main__":
    unittest.main()
