"""Excel export of a schedule: fixtures, home/away matrix, referees and constraints, in Polish or English."""

from __future__ import annotations

import io
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

HOT = PatternFill("solid", fgColor="FFEDD5")
HOME = PatternFill("solid", fgColor="DCFCE7")
AWAY = PatternFill("solid", fgColor="E0E7FF")
HEAD = PatternFill("solid", fgColor="1F2937")
TV = PatternFill("solid", fgColor="FEF3C7")
BOLD = Font(bold=True)
WHITE = Font(bold=True, color="FFFFFF")
BREAK = Border(left=Side(style="thick", color="C8102E"))
CENTER = Alignment(horizontal="center", vertical="center")

LANGS = ("pl", "en")

TEXT: dict[str, dict[str, str]] = {
    "pl": {
        "sheet_schedule": "Terminarz",
        "sheet_matrix": "Macierz dom-wyjazd",
        "sheet_referees": "Sędziowie",
        "sheet_conditions": "Warunki",
        "round": "Kolejka",
        "home": "Gospodarz",
        "away": "Gość",
        "tv": "Telewizja",
        "notes": "Uwagi",
        "date": "Data",
        "kickoff": "Godzina",
        "sunset": "Zachód słońca",
        "referee": "Sędzia",
        "referee_km": "Droga sędziego [km]",
        "hit": "hit",
        "hit_prime": "hit w gorącej kolejce",
        "holiday": "święto",
        "team": "Drużyna",
        "round_short": "K",
        "breaks": "Przerwy",
        "bye": "pauza",
        "H": "D",
        "A": "W",
        "total": "Razem",
        "legend": "Legenda: D = u siebie (zielone), W = na wyjeździe (niebieskie), czerwona kreska = przerwa "
        "(dwa mecze z rzędu w tym samym miejscu); pauza przerywa serię.",
        "city": "Miasto",
        "games": "Mecze",
        "km": "Droga [km]",
        "unavailable": "Niedostępny w kolejkach",
        "id": "Id",
        "kind": "Rodzaj",
        "text": "Treść",
        "k_tv": "Wybór telewizji",
        "k_pair": "Para bezpieczeństwa",
        "k_group": "Grupa bezpieczeństwa",
        "k_required": "Nakaz gry u siebie",
        "k_forbidden": "Zakaz gry u siebie",
        "k_match": "Mecz zakazany",
        "k_separated": "Mecze rozdzielone",
        "tv_text": "{a} – {b}, kolejka {round}",
        "tv_host": ", gospodarz: {host}",
        "pair_text": "{a} i {b} nie grają u siebie w tej samej kolejce",
        "group_text": "z {teams} u siebie najwyżej {max} w kolejce",
        "required_text": "{team} musi grać u siebie {rounds}",
        "forbidden_text": "{team} nie może grać u siebie {rounds}",
        "match_text": "{match} nie {rounds}",
        "separated_text": "{a} i {b} co najmniej {gap} kol. od siebie",
        "in_round": "w kolejce {list}",
        "in_rounds": "w kolejkach {list}",
    },
    "en": {
        "sheet_schedule": "Schedule",
        "sheet_matrix": "Home-away matrix",
        "sheet_referees": "Referees",
        "sheet_conditions": "Constraints",
        "round": "Round",
        "home": "Home",
        "away": "Away",
        "tv": "TV",
        "notes": "Notes",
        "date": "Date",
        "kickoff": "Kick-off",
        "sunset": "Sunset",
        "referee": "Referee",
        "referee_km": "Referee travel [km]",
        "hit": "marquee",
        "hit_prime": "marquee in a prime round",
        "holiday": "holiday",
        "team": "Team",
        "round_short": "R",
        "breaks": "Breaks",
        "bye": "bye",
        "H": "H",
        "A": "A",
        "total": "Total",
        "legend": "Legend: H = home (green), A = away (blue), red line = break (two games in a row at the same "
        "venue); a bye interrupts a streak.",
        "city": "City",
        "games": "Games",
        "km": "Travel [km]",
        "unavailable": "Unavailable in rounds",
        "id": "Id",
        "kind": "Kind",
        "text": "Description",
        "k_tv": "TV pick",
        "k_pair": "Security pair",
        "k_group": "Security group",
        "k_required": "Home game required",
        "k_forbidden": "No home game",
        "k_match": "Forbidden match",
        "k_separated": "Separated matches",
        "tv_text": "{a} – {b}, round {round}",
        "tv_host": ", hosted by {host}",
        "pair_text": "{a} and {b} never host in the same round",
        "group_text": "at most {max} of {teams} host in the same round",
        "required_text": "{team} must play at home {rounds}",
        "forbidden_text": "{team} can't play at home {rounds}",
        "match_text": "{match} not {rounds}",
        "separated_text": "{a} and {b} at least {gap} rounds apart",
        "in_round": "in round {list}",
        "in_rounds": "in rounds {list}",
    },
}


def _extras(data: dict[str, Any]):
    from matchwright.instance import InvalidInput, parse_instance

    try:
        inst = parse_instance(data)
    except (InvalidInput, KeyError, ValueError, TypeError):
        return None, {}
    return inst.extras, inst.holiday_names


def _rounds(rs: list[int], tx: dict[str, str]) -> str:
    return tx["in_round" if len(rs) == 1 else "in_rounds"].format(list=", ".join(map(str, rs)))


def _header(ws, row: list[str], freeze: str = "A2") -> None:
    ws.append(row)
    for cell in ws[ws.max_row]:
        cell.fill, cell.font, cell.alignment = HEAD, WHITE, CENTER
    ws.freeze_panes = freeze


def _widths(ws, widths: dict[int, float]) -> None:
    for col, w in widths.items():
        ws.column_dimensions[get_column_letter(col)].width = w


def to_xlsx(data: dict[str, Any], matches: list[dict[str, Any]], lang: str = "pl") -> bytes:
    if lang not in LANGS:
        raise ValueError(f"lang: expected one of {LANGS}")
    tx = TEXT[lang]
    ms = sorted(matches, key=lambda m: (int(m["round"]), str(m["home"])))
    ex, holidays = _extras(data)
    with_refs = ex is not None and bool(ex.referees) and any(m.get("referee") for m in ms)

    wb = Workbook()
    _schedule_sheet(wb.active, data, ms, ex, with_refs, holidays, tx)
    _matrix_sheet(wb.create_sheet(tx["sheet_matrix"]), [str(t) for t in data["teams"]], ms, tx)
    if with_refs:
        _referee_sheet(wb.create_sheet(tx["sheet_referees"]), ex, ms, tx)
    _conditions_sheet(wb.create_sheet(tx["sheet_conditions"]), data, tx)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _notes(r: int, hit: bool, ex, holidays: dict[int, str], tx: dict[str, str]) -> str:
    notes = []
    if hit:
        notes.append(tx["hit_prime"] if r in ex.hot_rounds else tx["hit"])
    if r in holidays:
        notes.append(holidays[r] or tx["holiday"])
    return ", ".join(notes)


def _schedule_sheet(
    ws, data: dict[str, Any], ms: list[dict], ex, with_refs: bool, holidays: dict[int, str], tx: dict[str, str]
) -> None:
    ws.title = tx["sheet_schedule"]
    tv = {(int(p["round"]), frozenset(p["teams"])): str(p["id"]) for p in data.get("tv_picks", [])}
    hot = set(ex.hot_clubs) if ex else set()
    by_id = {s.id: s for s in ex.referees} if with_refs else {}
    with_times = any(m.get("kickoff") for m in ms)
    _header(
        ws,
        [tx["round"], tx["home"], tx["away"], tx["tv"], tx["notes"]]
        + ([tx["date"], tx["kickoff"], tx["sunset"]] if with_times else [])
        + ([tx["referee"], tx["referee_km"]] if with_refs else []),
    )
    for m in ms:
        r = int(m["round"])
        pick = tv.get((r, frozenset((m["home"], m["away"]))), "")
        hit = m["home"] in hot and m["away"] in hot
        row = [r, m["home"], m["away"], pick, _notes(r, hit, ex, holidays, tx)]
        if with_times:
            row += [m.get("date", ""), m.get("kickoff", ""), m.get("sunset", "")]
        if with_refs:
            ref = by_id.get(m.get("referee") or "")
            row += [m.get("referee") or "", ex.dist(ref, m["home"]) if ref else ""]
        ws.append(row)
        if pick or hit:
            for cell in ws[ws.max_row]:
                cell.fill = TV if pick else HOT
    _widths(ws, {1: 9, 2: 18, 3: 18, 4: 11, 5: 24, 6: 12, 7: 9, 8: 12, 9: 9, 10: 12})
    ws.auto_filter.ref = ws.dimensions


def _matrix_sheet(wm, teams: list[str], ms: list[dict], tx: dict[str, str]) -> None:
    rounds = sorted({int(m["round"]) for m in ms})
    venue: dict[tuple[str, int], tuple[bool, str]] = {}
    for m in ms:
        venue[m["home"], int(m["round"])] = (True, m["away"])
        venue[m["away"], int(m["round"])] = (False, m["home"])

    _header(wm, [tx["team"], *[f"{tx['round_short']}{r}" for r in rounds], tx["breaks"]], freeze="B2")
    total = 0
    for t in teams:
        row: list[str | int] = [t]
        prev, breaks = None, []
        for r in rounds:
            v = venue.get((t, r))
            row.append(tx["bye"] if v is None else f"{tx['H'] if v[0] else tx['A']} {v[1]}")
            breaks.append(v is not None and prev is not None and v[0] == prev)
            prev = None if v is None else v[0]
        row.append(sum(breaks))
        total += sum(breaks)
        wm.append(row)
        for i, r in enumerate(rounds):
            cell = wm.cell(row=wm.max_row, column=2 + i)
            v = venue.get((t, r))
            if v is not None:
                cell.fill = HOME if v[0] else AWAY
            if breaks[i]:
                cell.border = BREAK
        wm.cell(row=wm.max_row, column=1).font = BOLD

    wm.append([tx["total"], *[""] * len(rounds), total])
    wm.cell(row=wm.max_row, column=1).font = BOLD
    wm.cell(row=wm.max_row, column=len(rounds) + 2).font = BOLD
    _widths(wm, {1: 16, **{2 + i: 15 for i in range(len(rounds))}, len(rounds) + 2: 9})
    wm.append([])
    wm.append([tx["legend"]])


def _referee_sheet(wr, ex, ms: list[dict], tx: dict[str, str]) -> None:
    _header(wr, [tx["referee"], tx["city"], tx["games"], tx["km"], tx["unavailable"]])
    for ref in ex.referees:
        mine = [m for m in ms if m.get("referee") == ref.id]
        wr.append(
            [
                ref.id,
                ref.city,
                len(mine),
                sum(ex.dist(ref, m["home"]) for m in mine),
                ", ".join(map(str, sorted(ref.unavailable))),
            ]
        )
    _widths(wr, {1: 9, 2: 18, 3: 8, 4: 12, 5: 24})


def _conditions_sheet(wc, data: dict[str, Any], tx: dict[str, str]) -> None:
    _header(wc, [tx["id"], tx["kind"], tx["text"]])
    for p in data.get("tv_picks", []):
        host = tx["tv_host"].format(host=p["home"]) if p.get("home") else ""
        wc.append(
            [p["id"], tx["k_tv"], tx["tv_text"].format(a=p["teams"][0], b=p["teams"][1], round=p["round"]) + host]
        )
    for s in data.get("security_pairs", []):
        wc.append([s["id"], tx["k_pair"], tx["pair_text"].format(a=s["teams"][0], b=s["teams"][1])])
    for g in data.get("security_groups", []):
        wc.append([g["id"], tx["k_group"], tx["group_text"].format(teams=", ".join(g["teams"]), max=g["max_home"])])
    for kind, label, text in (
        ("home_required", "k_required", "required_text"),
        ("home_forbidden", "k_forbidden", "forbidden_text"),
    ):
        for z in data.get(kind, []):
            wc.append([z["id"], tx[label], tx[text].format(team=z["team"], rounds=_rounds(z["rounds"], tx))])
    for f in data.get("forbidden_match", []):
        wc.append(
            [
                f["id"],
                tx["k_match"],
                tx["match_text"].format(match=" – ".join(f["teams"]), rounds=_rounds(f["rounds"], tx)),
            ]
        )
    for s in data.get("separated_matches", []):
        a, b = s["matches"]
        wc.append(
            [
                s["id"],
                tx["k_separated"],
                tx["separated_text"].format(a=" – ".join(a), b=" – ".join(b), gap=s["min_gap"]),
            ]
        )
    _widths(wc, {1: 8, 2: 22, 3: 70})
