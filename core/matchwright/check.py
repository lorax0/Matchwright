"""Independent schedule checker; every helper model's output passes through it before it is returned."""

from __future__ import annotations

from collections import defaultdict

from matchwright.instance import Instance
from matchwright.result import Match


def _msg(rule: str, ident: str | None, text: str) -> str:
    return f"{rule} [{ident}]: {text}" if ident else f"{rule}: {text}"


class _View:
    def __init__(self, matches: list[Match]):
        self.by_round: dict[int, list[tuple[str, str]]] = defaultdict(list)
        self.venue: dict[tuple[str, int], str] = {}
        self.meet: dict[frozenset, list[int]] = defaultdict(list)
        for m in matches:
            self.by_round[m.round].append((m.home, m.away))
            self.meet[frozenset((m.home, m.away))].append(m.round)
            self.venue.setdefault((m.home, m.round), "H")
            self.venue.setdefault((m.away, m.round), "A")

    def at_home(self, team: str, r: int) -> bool:
        return self.venue.get((team, r)) == "H"

    def rounds_of(self, pair) -> list[int]:
        return self.meet.get(frozenset(pair), [])


def violations(inst: Instance, matches: list[Match]) -> list[str]:
    bad_format = _format(inst, matches)
    if bad_format:
        return bad_format
    v = _View(matches)
    out: list[str] = []
    for rule in (
        _one_game_per_round,
        _round_robin,
        _tv_picks,
        _security,
        _max_streak,
        _home_rounds,
        _forbidden_matches,
        _separated_matches,
    ):
        out += rule(inst, v)
    out += _played_rounds(inst, matches)
    return out


def _format(inst: Instance, matches: list[Match]) -> list[str]:
    known = set(inst.teams)
    return [
        _msg("format", None, f"invalid match {m.home}-{m.away} in round {m.round}")
        for m in matches
        if m.round not in inst.rounds or m.home not in known or m.away not in known or m.home == m.away
    ]


def _one_game_per_round(inst: Instance, v: _View) -> list[str]:
    out = []
    for r in inst.rounds:
        count: dict[str, int] = defaultdict(int)
        for h, a in v.by_round[r]:
            count[h] += 1
            count[a] += 1
        idle = [t for t in inst.teams if count[t] == 0]
        out += [
            _msg("one_game_per_round", None, f"{t} plays {count[t]} times in round {r}")
            for t in inst.teams
            if count[t] > 1
        ]
        if not inst.has_byes:
            out += [_msg("one_game_per_round", None, f"{t} does not play in round {r}") for t in idle]
        elif len(idle) != 1:
            out.append(_msg("byes", None, f"{len(idle)} teams rest in round {r}, expected one"))
    return out


def _round_robin(inst: Instance, v: _View) -> list[str]:
    teams, out = inst.teams, []
    if inst.legs == 1:
        for i, a in enumerate(teams):
            for b in teams[i + 1 :]:
                n = len(v.rounds_of((a, b)))
                if n != 1:
                    out.append(_msg("round_robin", None, f"{a}-{b} meet {n} times"))
        return out

    played: dict[tuple[str, str], int] = defaultdict(int)
    for r in inst.rounds:
        for h, a in v.by_round[r]:
            played[h, a] += 1
    for h in teams:
        for a in teams:
            if h != a and played[h, a] != 1:
                out.append(_msg("round_robin", None, f"{h} hosts {a} {played[h, a]} times"))
    if inst.mode != "in_season":
        L = inst.rounds_per_leg
        for r in range(1, L + 1):
            if {(a, h) for h, a in v.by_round[r]} != set(v.by_round[r + L]):
                out.append(_msg("mirror", None, f"round {r + L} does not mirror round {r}"))
    return out


def _tv_picks(inst: Instance, v: _View) -> list[str]:
    out = []
    for p in inst.tv_picks:
        hit = [(h, a) for h, a in v.by_round.get(p.round, []) if {h, a} == set(p.teams)]
        if not hit:
            out.append(_msg("tv_pick", p.id, f"{p.teams[0]}-{p.teams[1]} is not played in round {p.round}"))
        elif p.home is not None and all(h != p.home for h, _ in hit):
            out.append(_msg("tv_pick", p.id, f"{p.home} does not host in round {p.round}"))
    return out


def _security(inst: Instance, v: _View) -> list[str]:
    groups: list[tuple[str, tuple[str, ...], int, str]]
    groups = [(s.id, s.teams, 1, "security_pair") for s in inst.security_pairs]
    groups += [(g.id, g.teams, g.max_home, "security_group") for g in inst.security_groups]
    out = []
    for gid, members, limit, code in groups:
        for r in inst.rounds:
            hosts = [t for t in members if v.at_home(t, r)]
            if len(hosts) > limit:
                out.append(_msg(code, gid, f"round {r} hosts: {', '.join(hosts)} (limit {limit})"))
    return out


def _max_streak(inst: Instance, v: _View) -> list[str]:
    k, out = inst.max_streak, []
    for t in inst.teams:
        run, prev = 0, None
        for r in inst.rounds:
            place = v.venue.get((t, r))
            run = run + 1 if place is not None and place == prev else (1 if place is not None else 0)
            prev = place
            if run == k + 1:
                out.append(_msg("max_streak", None, f"{t}: {k + 1} games in a row at the same venue (up to round {r})"))
    return out


def _home_rounds(inst: Instance, v: _View) -> list[str]:
    out = [
        _msg("home_forbidden", z.id, f"{z.team} hosts in round {r}")
        for z in inst.home_forbidden
        for r in z.rounds
        if v.at_home(z.team, r)
    ]
    out += [
        _msg("home_required", z.id, f"{z.team} does not host in round {r}")
        for z in inst.home_required
        for r in z.rounds
        if not v.at_home(z.team, r)
    ]
    return out


def _forbidden_matches(inst: Instance, v: _View) -> list[str]:
    out = []
    for f in inst.forbidden_match:
        played = set(v.rounds_of(f.teams))
        out += [
            _msg("forbidden_match", f.id, f"{f.teams[0]}-{f.teams[1]} in round {r}") for r in f.rounds if r in played
        ]
    return out


def _separated_matches(inst: Instance, v: _View) -> list[str]:
    out = []
    for s in inst.separated_matches:
        first, second = set(v.rounds_of(s.matches[0])), set(v.rounds_of(s.matches[1]))
        if any(abs(r1 - r2) < s.min_gap for r1 in first for r2 in second):
            out.append(_msg("separated_matches", s.id, f"matches closer than {s.min_gap} rounds"))
    return out


def _played_rounds(inst: Instance, matches: list[Match]) -> list[str]:
    if not inst.previous:
        return []
    new = {(m.round, m.home, m.away) for m in matches}
    return [
        _msg("played_rounds", None, f"already played match {h}-{a} in round {r} was changed")
        for r, h, a in inst.previous
        if r <= inst.played_rounds and (r, h, a) not in new
    ]
