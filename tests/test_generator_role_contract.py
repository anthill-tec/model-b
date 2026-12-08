"""RED-phase gates for CR-MDB-017 §S6 (cycle C3) — the generator's registration
line (§S6a) and its per-stack tier guidance (§S6b).

Written BEFORE the GREEN-phase work lands (the four role templates lose
``--phase`` and gain ``--role``/``--cycle``; each stack TOML gains a
``tier_guidance`` key; the templates gain the shared tier preamble; all 16
definitions are regenerated), so these assertions are expected to FAIL against
the current tree. Measured at authoring time on
``feature/CR-MDB-017-client-role-contract-sync`` @ ``b1b013d``: 20 ``--phase``
occurrences under ``generator/`` (4 templates + 16 generated agents), zero
``--role`` and zero ``--cycle`` in any template or generated agent, and zero
``tier_guidance`` keys across the stack TOMLs.

Scope boundary (CR §S6, final AC): this module neither creates nor asserts the
absence of ``generator/stacks/rust.toml``. Rust belongs to CR-MDB-024, which
DEPENDS on this CR — an assertion that the file does not exist would break its
own dependent on landing. Every stack and role list here is therefore DERIVED
by globbing ``generator/stacks/*.toml``, ``generator/templates/*.md.tmpl`` and
``generator/agents/*.md``; nothing is hardcoded to the present four, so a fifth
stack widens these gates instead of breaking them.

All scanning walks the tree in Python (``pathlib``) — no shelling out to grep.
The single exception is the ``build.py --check`` drift gate, justified in its
own method docstring. Failure messages carry ``file:line`` so the GREEN agent
gets a work list rather than a boolean.
"""

import re
import subprocess
import sys
import tomllib
import unittest
from pathlib import Path

from tests._helpers import read_text as _text

REPO_ROOT = Path(__file__).resolve().parents[1]
GENERATOR_DIR = REPO_ROOT / "generator"
TEMPLATES_DIR = GENERATOR_DIR / "templates"
STACKS_DIR = GENERATOR_DIR / "stacks"
AGENTS_DIR = GENERATOR_DIR / "agents"

DN_PLAN_REVIEW = "docs/research/DN-rationalization-plan-review.md"

# MIGRATED at CR-MDB-109 (§S4.2): TIER_VOCABULARY and STACK_RUN_VERBS removed with the
# preamble and tier-guidance wording checks that read them.

# ``--phase`` is retired fleet-wide; ``--phaseless`` etc. would still be a hit,
# so the boundary only excludes word/hyphen continuation on the right.
PHASE_RE = re.compile(r"--phase(?![\w-])")
# MIGRATED at CR-MDB-113 (§S4.1): ROLE_RE removed with the template role-flag scan it served.
# Word-boundaried so ``--cycles`` (and ``--cycle-kind``) cannot satisfy a
# ``--cycle`` requirement.
CYCLE_RE = re.compile(r"--cycle(?![\w-])")

# MIGRATED at CR-MDB-113 (§S4.1, ruling 4): CYCLE_WORD_RE, REQUIRED_WORD_RE and REFUSAL_WORD_RE
# removed with the prose check they served (the template's REQUIRED and 409 wording above its
# register command). The data check reads the register commands themselves.
REPORT_ROLE_RE = re.compile(r"--role\s+report(?![\w-])")
DECLINED_RE = re.compile(
    r"(?i)(declined|closed|withdrawn|not to be built|never built|must not be built|"
    r"will not be built|won't be built)"
)
# MIGRATED at CR-MDB-109 (§S4.2): BUN_TIER_VERB_RE and RUN_DECLARED_SCRIPT_RE removed with the bun
# tier-verb check. UNREACHABLE_RE stays for arduino's HIL check.
UNREACHABLE_RE = re.compile(
    r"(?i)(cannot|can't|can not|unreachable|unavailable|not honou?r|"
    r"no\s+\w+\s+tier|never\s+report|out of reach|not\s+available)"
)


def _rel(path):
    """Repo-relative POSIX path for a failure message."""
    return path.relative_to(REPO_ROOT).as_posix()


def _lines(path):
    """1-based (lineno, line) pairs."""
    return list(enumerate(_text(path).splitlines(), start=1))


def _generator_text_files():
    """Every decodable file under generator/, caches excluded, sorted."""
    found = []
    for path in sorted(GENERATOR_DIR.rglob("*")):
        if not path.is_file():
            continue
        if "__pycache__" in path.parts:
            continue
        try:
            path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, ValueError):
            continue
        found.append(path)
    return found


def _stack_names():
    """Stack ids derived from generator/stacks/*.toml — never hardcoded."""
    return sorted(p.stem for p in STACKS_DIR.glob("*.toml"))


def _role_names():
    """Role ids derived from generator/templates/*.md.tmpl — never hardcoded."""
    return sorted(p.name[: -len(".md.tmpl")] for p in TEMPLATES_DIR.glob("*.md.tmpl"))


# MIGRATED at CR-MDB-113 (§S4.1): _template_path removed; the role contract is checked on the
# rendered definitions only.


AGENT_NAME_RE = re.compile(r"^(?P<stack>.+)-(?P<role>[^-]+)-agent\.md$")


def _generated_agents():
    """(stack, role, path) for every generated definition, glob-derived."""
    agents = []
    for path in sorted(AGENTS_DIR.glob("*.md")):
        match = AGENT_NAME_RE.match(path.name)
        if not match:
            continue
        agents.append((match.group("stack"), match.group("role"), path))
    return agents


def _stack_params(stack):
    with (STACKS_DIR / f"{stack}.toml").open("rb") as handle:
        return tomllib.load(handle)


def _key_lineno(stack, key):
    """1-based line of a top-level TOML key, or the file's line 1 if absent."""
    pattern = re.compile(r"^\s*" + re.escape(key) + r"\s*=")
    for lineno, line in _lines(STACKS_DIR / f"{stack}.toml"):
        if pattern.match(line):
            return lineno
    return 1


def _hits(path, regex):
    """[(lineno, line)] for every line of path matching regex."""
    return [(lineno, line) for lineno, line in _lines(path) if regex.search(line)]


def _fmt(entries):
    """Render a ``file:line`` work list, one entry per line."""
    return "\n".join(f"  {rel}:{lineno}: {text.strip()}" for rel, lineno, text in entries)


# MIGRATED at CR-MDB-113 (§S4.1, ruling 4): EXTRA_ROLE_FLAGS removed — the exact key set that
# made `report` VERIFY's alone. A `--role report` register command may stand in any definition;
# the data check requires only that it binds no `--cycle`.


def _register_commands(stack, path):
    """``[(lineno, line)]`` for every line of a rendered definition that carries its stack's
    register command (``register_command`` in ``generator/stacks/<stack>.toml``)."""
    command = _stack_params(stack)["register_command"]
    return [(lineno, line) for lineno, line in _lines(path) if command in line]


def _role_flag_problems(role, commands):
    """``[(lineno, message)]`` over a definition's register commands (``(lineno, line)`` pairs):
    one of them carries ``--role <ROLE>``, the role's own case-exact enumeration, and every
    ``--role report`` register command binds no ``--cycle``.

    MIGRATED at CR-MDB-113 (§S4.1, ruling 4): no longer refuses a ``report`` flag outside VERIFY,
    and reads the rendered register commands instead of the template lines."""
    expected = role.upper()
    own = re.compile(r"--role\s+" + expected + r"(?![\w-])")
    problems = []
    if not any(own.search(line) for _, line in commands):
        anchor = commands[0][0] if commands else 1
        problems.append((anchor, f"expected a register command carrying `--role {expected}` — "
                                 "not present"))
    for lineno, line in commands:
        if REPORT_ROLE_RE.search(line) and CYCLE_RE.search(line):
            problems.append((lineno, "a `--role report` register command binds `--cycle`"))
    return problems


def _cycle_binding_problems(role, commands):
    """``[(lineno, message)]``: every register command carrying the TDD role's own ``--role <ROLE>``
    binds ``--cycle``, as the server refuses an unbound TDD registration (409).

    MIGRATED at CR-MDB-113 (§S4.1): the prose check — a REQUIRED and a 409 line above the
    template's register command — is removed; the command's own ``--cycle`` is what is checked."""
    own = re.compile(r"--role\s+" + role.upper() + r"(?![\w-])")
    return [(lineno, f"the `--role {role.upper()}` register command binds no `--cycle`")
            for lineno, line in commands if own.search(line) and not CYCLE_RE.search(line)]


HEADING_RE = re.compile(r"^(#{1,6})\s+(.*)$")


def _tier_section(path):
    """Extract the tier-guidance section of a rendered agent.

    Returns ``(heading_lineno, section_text)`` for the first markdown heading
    whose text mentions "tier", running to the next heading of the same or a
    higher level (the structure the generator already uses for "## Stack
    mechanics"). Returns ``(0, None)`` when no such section exists — which is
    the state today, and is reported as the failure rather than crashing.

    Deliberately does NOT pin the heading's exact wording: the CR specifies the
    section's CONTENT and its shared/per-stack split, not its title.
    """
    lines = _text(path).splitlines()
    start = None
    level = 0
    for index, line in enumerate(lines):
        match = HEADING_RE.match(line)
        if not match:
            continue
        if start is None:
            if "tier" in match.group(2).lower():
                start = index
                level = len(match.group(1))
            continue
        if len(match.group(1)) <= level:
            return start + 1, "\n".join(lines[start:index])
    if start is None:
        return 0, None
    return start + 1, "\n".join(lines[start:])


class GeneratorRoleContractS6aTest(unittest.TestCase):
    """§S6a — the registration line the 16 generated agents instruct.

    ``--phase`` is hard-coded in all four role templates and propagated into
    all 16 definitions, so every generated agent currently instructs a
    registration that cannot parse; and with ``--cycle`` absent, even a
    corrected ``--role`` would be refused 409 for the four TDD roles.
    """

    def test_s6a_no_phase_flag_anywhere_under_generator(self):
        """Zero `--phase` under generator/ — templates, stacks AND agents."""
        found = []
        for path in _generator_text_files():
            for lineno, line in _hits(path, PHASE_RE):
                found.append((_rel(path), lineno, line))
        self.assertEqual(
            found,
            [],
            "`--phase` is retired fleet-wide (CR-MDB-017 §S6a) but still occurs "
            f"{len(found)} time(s) under generator/:\n{_fmt(found)}",
        )

    # MIGRATED at CR-MDB-113 (§S4.1, ruling 4): test_s6a_each_role_template_emits_case_exact_role_flag
    # and test_s6a_each_role_template_emits_cycle_flag removed — template-line checks the one data
    # check over the rendered definitions below now carries (the own `--role <ROLE>`, its
    # `--cycle`, and no `--cycle` on a `--role report` command).

    # MIGRATED at CR-MDB-113 (§S4.1): test_s6a_templates_state_the_cycle_binding_rule_above_the_command
    # removed — it pinned the template's REQUIRED and 409 wording above its register command, the
    # First Actions 1 prose this CR rescopes to a CR's cycles.
    # MIGRATED at CR-MDB-113 (§S4.1, ruling 4): test_s6a_role_flag_check_accepts_verifys_report_line_and_bites_elsewhere
    # and test_s6a_cycle_binding_anchor_is_the_branch_mode_command removed — the helper's own proof
    # that `report` is VERIFY's alone ("emits `--role report`, expected `RED`") and of its prose
    # anchor.

    def test_s6a_each_rendered_definition_registers_its_own_role_and_report_binds_no_cycle(self):
        """The data check over the rendered definitions (``generator/agents/*.md``): each one's
        register commands carry its own case-exact ``--role <ROLE>`` bound to ``--cycle``, and
        every ``--role report`` register command binds no ``--cycle``.

        MIGRATED at CR-MDB-113 (§S4.1, ruling 4; was test_s6a_all_generated_agents_carry_role_and_cycle,
        which searched the whole text): the roles and the commands are read from the register
        command lines, and a ``--role report`` command may stand in any role's definition.
        """
        agents = _generated_agents()
        self.assertTrue(agents, "no generated definitions found under generator/agents/")
        problems = []
        for stack, role, path in agents:
            commands = _register_commands(stack, path)
            problems.extend((_rel(path), lineno, message)
                            for lineno, message in _role_flag_problems(role, commands))
            problems.extend((_rel(path), lineno, message)
                            for lineno, message in _cycle_binding_problems(role, commands))
        self.assertEqual(
            problems,
            [],
            f"every one of the {len(agents)} rendered definitions registers its own role bound to "
            f"a cycle, and binds no cycle to a `--role report` registration:\n{_fmt(problems)}",
        )

    def test_s6a_generated_agents_are_not_hand_edited(self):
        """`python3 generator/build.py --check` exits 0 — no hand-edit, no drift.

        This is the ONE assertion in the module that shells out. It is
        justified because the CR names this exact command as the drift gate
        ("prove `--check` clean; no generated file is hand-edited"): the
        property under test IS the exit status of that command, so
        re-implementing the render-and-diff in the test would assert a
        second, divergent gate instead of the one the CR specifies.

        Unlike its siblings this gate is GREEN today (the tree is clean at
        b1b013d). It is here as the anti-regression half of §S6a: it trips the
        moment GREEN edits a file under generator/agents/ by hand instead of
        regenerating it from a template or stack edit.
        """
        completed = subprocess.run(
            [sys.executable, "generator/build.py", "--check"],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
        )
        self.assertEqual(
            completed.returncode,
            0,
            "generator/build.py --check reported drift — a generated definition was "
            "hand-edited instead of regenerated (CR-MDB-017 §S6a):\n"
            f"  stdout: {completed.stdout.strip()}\n  stderr: {completed.stderr.strip()}",
        )


class GeneratorRoleContractS6bTest(unittest.TestCase):
    """§S6b — tier guidance is a shared preamble plus a PER-STACK half.

    A single generic tier paragraph is factually wrong for three of the four
    stacks, because the toolchains do not share a tier mechanism. The
    VOCABULARY is fleet-uniform; the HONOURABILITY is not — hence the split.
    """

    def test_s6b_each_stack_toml_declares_its_own_tier_guidance(self):
        """Each generator/stacks/*.toml carries a non-empty `tier_guidance` key."""
        stacks = _stack_names()
        self.assertTrue(stacks, "no stack TOMLs found under generator/stacks/")
        problems = []
        for stack in stacks:
            params = _stack_params(stack)
            value = params.get("tier_guidance")
            if not isinstance(value, str) or not value.strip():
                problems.append(
                    (f"generator/stacks/{stack}.toml", _key_lineno(stack, "tier_guidance"),
                     "missing or empty top-level `tier_guidance` string key")
                )
        self.assertEqual(
            problems,
            [],
            "every stack must carry its own tier guidance as stack DATA, not a generic "
            f"block in the template (CR-MDB-017 §S6b):\n{_fmt(problems)}",
        )

    def test_s6b_each_stacks_tier_guidance_renders_into_all_of_its_agents(self):
        """Each stack's `tier_guidance` text reaches every one of its agents."""
        problems = []
        for stack, _role, path in _generated_agents():
            guidance = _stack_params(stack).get("tier_guidance")
            if not isinstance(guidance, str) or not guidance.strip():
                problems.append(
                    (f"generator/stacks/{stack}.toml", _key_lineno(stack, "tier_guidance"),
                     f"no tier_guidance to render into {path.name}")
                )
                continue
            heading_lineno, section = _tier_section(path)
            if section is None:
                problems.append((_rel(path), 1, "no tier-guidance section in this definition"))
                continue
            if guidance.strip() not in section:
                problems.append(
                    (_rel(path), heading_lineno,
                     f"tier section does not contain {stack}'s own tier_guidance text")
                )
        self.assertEqual(
            problems,
            [],
            "the per-stack half must render verbatim from each stack's tier_guidance key "
            f"(CR-MDB-017 §S6b):\n{_fmt(problems)}",
        )

    def test_s6b_shared_preamble_is_identical_across_stacks(self):
        """The shared preamble renders byte-identically across all stacks.

        Preamble := the rendered tier section with that stack's own
        `tier_guidance` text removed. Compared per role across stacks (only
        newline padding at the region edges is normalised). The section
        HEADING is part of the preamble, so it must not interpolate a
        stack-specific value such as ${display_name}.
        """
        by_role = {}
        problems = []
        for stack, role, path in _generated_agents():
            heading_lineno, section = _tier_section(path)
            if section is None:
                problems.append((_rel(path), 1, "no tier-guidance section in this definition"))
                continue
            guidance = _stack_params(stack).get("tier_guidance")
            if isinstance(guidance, str) and guidance.strip() in section:
                section = section.replace(guidance.strip(), "", 1)
            by_role.setdefault(role, []).append((stack, path, heading_lineno, section.strip()))
        for role, entries in sorted(by_role.items()):
            reference_stack, reference_path, reference_lineno, reference = entries[0]
            for stack, path, lineno, preamble in entries[1:]:
                if preamble != reference:
                    problems.append(
                        (_rel(path), lineno,
                         f"{stack} {role} preamble differs from {reference_stack}'s "
                         f"({_rel(reference_path)}:{reference_lineno})")
                    )
        self.assertEqual(
            problems,
            [],
            "the shared tier preamble renders ONCE from the template and must be identical "
            f"across stacks (CR-MDB-017 §S6b):\n{_fmt(problems)}",
        )

    # MIGRATED at CR-MDB-109 (§S4.2, PRD D6 2026-12-06): removed whole, not rewritten or
    # narrowed to the untouched stacks —
    # test_s6b_preamble_names_the_fleet_uniform_tier_vocabulary (the shared tier preamble names
    # unit/module/integration/e2e/bdd/regression), test_s6b_preamble_does_not_name_a_stack_run_verb_
    # in_place_of_the_vocabulary (no `bun test`/`pytest`/`mvn test`/`arduino-cli` in it),
    # test_s6b_every_stack_names_the_tiers_it_cannot_honour (each tier_guidance binds a negation to
    # a tier word on one line), test_s6b_bun_tier_guidance_names_the_clients_tier_verbs (bun's
    # tier_guidance names `bun-crucible.py <tier>`, never "run the declared script") and its bite
    # test test_s6b_bun_tier_verb_checks_bite_on_the_old_guidance. The "Test tiers" text and
    # tier_guidance are reviewed under CR-MDB-109 AC1.

    def test_s6b_arduino_no_longer_calls_hil_unreachable_from_the_native_host(self):
        """arduino's tier_guidance no longer calls HIL unreachable from the native host.

        REVERSED (CR-MDB-108 §S10/§S11, Crucible 0.5.0; was CR-MDB-017 §S6b's requirement that
        it does): ``arduino-crucible.py integration`` runs ``tests/sim`` and ``e2e`` runs
        ``tests/hil`` through the client, so no line naming HIL states it unreachable from the
        native host. The line's predicate is the old guard's, negated.
        """
        stacks = _stack_names()
        if "arduino" not in stacks:
            self.skipTest("no arduino stack in generator/stacks/")
        lineno = _key_lineno("arduino", "tier_guidance")
        guidance = _stack_params("arduino").get("tier_guidance") or ""
        hil_lines = [line for line in guidance.splitlines() if re.search(r"(?i)\bHIL\b", line)]
        qualified = [
            line.strip() for line in hil_lines
            if UNREACHABLE_RE.search(line) and re.search(r"(?i)\b(native|host)\b", line)
        ]
        self.assertEqual(
            qualified,
            [],
            "arduino tier_guidance still calls HIL unreachable from the native host, which "
            "Crucible 0.5.0's arduino `integration` (tests/sim) and `e2e` (tests/hil) replaced "
            f"(CR-MDB-108 §S11): generator/stacks/arduino.toml:{lineno}",
        )

    # MIGRATED at CR-MDB-109 (§S4.2): test_s6b_no_stacks_tier_text_is_a_copy_of_anothers (no two
    # stacks' tier_guidance texts equal) removed whole, not rewritten.


class GeneratorRoleContractDNTest(unittest.TestCase):
    """Consistency follow-up carried from cycle C2 — NOT a §S6 criterion.

    C2's report flagged that ``docs/research/DN-rationalization-plan-review.md``
    still records a ``vscode-crucible.py`` client as an open ask in its
    "Scripts / AXI wave" section, while PRD §D7 records that request as
    DECLINED (user ruling, Sandesh #1370: a Crucible client targets a LANGUAGE
    STACK, and VS Code is an EDITOR). Two design documents disagreeing about a
    live ask is the same defect class §S4 sweeps for in the bundles, so it is
    gated here rather than left to a future reader to discover.

    The gate is section-scoped and satisfied either by marking the ask declined
    or by removing it — it does not dictate the wording of the fix.
    """

    def test_dn_plan_review_records_the_vscode_client_ask_as_declined(self):
        """The DN's Scripts/AXI-wave vscode-crucible.py ask reads as declined."""
        path = REPO_ROOT / DN_PLAN_REVIEW
        lines = _text(path).splitlines()
        start = None
        level = 0
        end = len(lines)
        for index, line in enumerate(lines):
            match = HEADING_RE.match(line)
            if not match:
                continue
            if start is None:
                if "scripts" in match.group(2).lower() and "axi" in match.group(2).lower():
                    start = index
                    level = len(match.group(1))
                continue
            if len(match.group(1)) <= level:
                end = index
                break
        self.assertIsNotNone(
            start, f"no 'Scripts / AXI wave' section found in {DN_PLAN_REVIEW}"
        )
        if start is None:  # pragma: no cover - assertIsNotNone already failed
            return
        problems = []
        for offset, line in enumerate(lines[start:end]):
            if "vscode-crucible.py" in line and not DECLINED_RE.search(line):
                problems.append((DN_PLAN_REVIEW, start + offset + 1, line))
        self.assertEqual(
            problems,
            [],
            "the DN still records the vscode-crucible.py client as an open ask, "
            "contradicting PRD §D7 which records it DECLINED (Sandesh #1370):\n"
            f"{_fmt(problems)}",
        )


if __name__ == "__main__":
    unittest.main()
