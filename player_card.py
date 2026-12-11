"""
player_card.py — click into a player: one prop on one screen (Nov 24).

Owner, Nov 24: "I like the ability to click into a player or game to see things" -- without giving up any of H2's
data, and in H2's own look (h2_brand.py), not another site's. The card for one board play:

  * the header: player, team vs opponent, start time, the Bet? verdict and Use tag;
  * the numbers: tonight's line and price, the projection, the model's chance and the Earned chance, L5 / L10 and the
    whole recent stretch against tonight's line;
  * his recent games as bars against tonight's line (H2 blue = cleared for the pick's side, slate = didn't, gold dashed
    = the line, light-blue dotted = the projection);
  * the read: why the model likes it, its cushion and any warnings;
  * the game: blowout risk.

Recent games come from the play's own reads (slate_props: "_values", newest first) -- the same numbers L5 / L10 use.
"""
from __future__ import annotations

from typing import Dict, List, Optional, Tuple

import h2_brand as HB


def cleared(v: float, line: float, side: str) -> bool:
    import props_engine as PE
    if side == "Under":
        return (not PE.clears(v, line)) and v != PE.threshold(line)
    return bool(PE.clears(v, line))


def bars(values: List[float], line: Optional[float], side: str, n: int = 10) -> List[Dict]:
    """Chronological (oldest left) bars: {"Game", "Value", "Cleared"}; the newest is "Last"."""
    vals = list(values or [])[:n][::-1]
    n = len(vals)
    out = []
    for i, v in enumerate(vals):
        back = n - i
        out.append({"Game": "Last" if back == 1 else f"{back} ago", "Order": i, "Value": v,
                    # no line (e.g. a King of the Court PRA read): every game in H2 blue, nothing to clear
                    "Cleared": True if line is None else (side in ("Over", "Under") and cleared(v, line, side))})
    return out


def hit_text(values: List[float], line: Optional[float], side: str, n: Optional[int] = None) -> str:
    vals = list(values or [])[:n] if n else list(values or [])
    if line is None or not vals or side not in ("Over", "Under"):
        return "—"
    k = sum(cleared(v, line, side) for v in vals)
    return f"{k}/{len(vals)} ({k / len(vals):.0%})"


# --------------------------------------------------------------------------- lean, trend and form (Nov 27)
# Owner, Nov 27 (Darren Harris: "Under 14.5" in gold with a 14.3 projection, the Under 2-of-5 lately, and a Pts+Reb
# projection a point under his form with the reason buried at the bottom): the header says when there's no real lean,
# a chip says whether his recent games agree with the side, and a line says why the projection differs from his form.
def lean_gap(projection, line) -> Optional[float]:
    try:
        return None if projection is None or line is None else float(projection) - float(line)
    except (TypeError, ValueError):
        return None


def no_lean(p: Dict, bet: str = "") -> bool:
    """A side with nothing behind it: not a bet, and the projection within a hair of the line (the larger of 0.35 or
    4% of the line) -- shown as "No lean", not as a gold pick."""
    if bet and "Info only" not in bet and "No edge" not in bet:
        return False
    g, line = lean_gap(p.get("Projection"), p.get("Line")), p.get("Line")
    if g is None:
        return False
    return abs(g) < max(0.35, 0.04 * abs(float(line)))


def trend(values: List[float], line, side: str, n: int = 5) -> Optional[Dict]:
    """{"text", "tone"}: do his last n games agree with the side? None with fewer than 4 games or no side."""
    vals = list(values or [])[:n]
    if line is None or side not in ("Over", "Under") or len(vals) < 4:
        return None
    k = sum(cleared(v, line, side) for v in vals)
    other = "Over" if side == "Under" else "Under"
    if k / len(vals) >= 0.6:
        return {"text": f"📈 Trend agrees ({k} of {len(vals)})", "tone": "agree"}
    if k / len(vals) <= 0.4:
        return {"text": f"↔️ Trend leans {other} ({len(vals) - k} of {len(vals)})", "tone": "against"}
    return {"text": f"Trend split ({k} of {len(vals)})", "tone": "split"}


# Nov 30 (owner: "the card may say under but on the same card the trend shows the over ... without much of an
# explanation"; research tools/trend_study.py on every graded read with 5+ earlier games, Oct 11 - Nov 29):
#   NBA, 9,172 reads: the model's side won 50.2% when his last 5 agreed and 49.7% when they disagreed -- the trend alone
#   predicted about as well as a coin. BUT when his last 5 ALL went the other way, the model's side won only 41% (173).
#   Calibration (Brier, lower is better): the books' no-vig chance 0.247, a coin 0.250, last-10 rate 0.259, the
#   model's own chance 0.271 -- the books' price is the best single guide, and the model's raw chance is worse than a
#   coin on its own. The earned chance (books + the share of the model's disagreement its record has earned) is the one
#   to read. NHL: the books 0.201, the model 0.207, last-10 0.218.
TREND_STUDY = {"NBA": {"n": 173, "won": 0.41, "reads": 9172}}


NO_LEAN = 0.01          # within a point of 50%: no lean either way


def verdict(p: Dict, sport: str = "") -> Optional[Dict]:
    """One line at the top of the card that reconciles its signals: {"tone": ok / caution / pass, "text"}. The side
    stays the board's; this says whether to trust it, and why when the recent games disagree."""
    side, line = p.get("Side") or "", _f(p.get("Line"))
    if side not in ("Over", "Under") or line is None:
        return None
    other = "Over" if side == "Under" else "Under"
    vals = [v for v in (p.get("_values") or []) if v is not None][:5]
    k = sum(cleared(v, line, side) for v in vals) if len(vals) >= 4 else None
    earned_, need = _f(p.get("_earned")), None
    try:
        import props_money as PMS
        need = PMS.needed(p.get("RealPrice"), bool(p.get("Pickem")) or p.get("RealPrice") is None)
    except Exception:                                           # noqa: BLE001
        need = None
    books = _f(p.get("MarketProb")) if not p.get("Pickem") else None
    st_ = TREND_STUDY.get(sport)
    if k == 0 and len(vals) >= 5:
        txt = (f"**Pass.** His last {len(vals)} games all went {other}. When every one of a player's last five went "
               f"against the model's side, that side won only "
               + (f"{st_['won']:.0%} of the time ({st_['n']} {sport} picks)" if st_ else "about 4 times in 10")
               + " — on this pattern the recent games have been right more often than the model.")
        return {"tone": "pass", "text": txt}
    import pick_gate as PG                                      # Dec 2 (scrub: a card that argues with itself)
    proj = _f(p.get("Projection"))
    if PG.against_projection({"side": side, "line": line, "projection": proj}):
        return {"tone": "caution",
                "text": (f"**No lean — the pick and the projection disagree.** The board's side is {side} {line:g}, "
                         f"but the projection ({proj:.1f}) is on the {other} side. The {side} comes from the books' "
                         f"price, not from the model's own number — not a bet either way.")}
    if PG.cold(sport, p.get("Market"), side):
        return {"tone": "caution",
                "text": (f"**{side} — a cold market, not a bet.** {p.get('Market')} {side} calls have been hitting "
                         f"well below their stated chance lately; it stays off the picks until its record recovers.")}
    if earned_ is not None and need is not None and earned_ < need:
        # Dec 2 (owner: Ngongba rebounds -- "Lean Over" while the Over's earned chance was 47.6%): the lean follows
        # the EARNED chance, not the projection. Under 50% for the projected side, the lean is the other side;
        # within NO_LEAN of 50%, no lean. The projection itself is still shown below.
        if abs(earned_ - 0.5) <= NO_LEAN:
            head = (f"**No lean, not a bet.** The pick is {side}, but its earned chance is {earned_:.1%} — "
                    f"a coin flip")
        elif earned_ < 0.5:
            head = (f"**Lean {other}, not a bet.** The pick is {side}, but the {side}'s earned chance is "
                    f"{earned_:.1%}, so the {other} is the likelier side (about {1 - earned_:.1%}) — still not enough "
                    f"to bet")
        else:
            head = f"**Lean {side}, not a bet.** Its earned chance is {earned_:.1%}"
        txt = (head + f", under the {need:.1%} "
               + ("this price needs" if p.get("RealPrice") is not None and not p.get("Pickem")
                  else "a pick'em line needs (no sportsbook price yet)") + " to break even.")
        if k is not None and k <= 2:
            txt += f" His recent games also point the other way ({len(vals) - k} of {len(vals)} went {other})."
        return {"tone": "caution", "text": txt}
    why = []
    if books is not None:
        why.append(f"the books put the {side} at {books:.0%}" + (" too" if books >= 0.5 else ""))
    if earned_ is not None:
        why.append(f"its earned chance is {earned_:.0%}")
    if k is not None and k <= 2:
        txt = (f"**{side}, even though {len(vals) - k} of his last {len(vals)} went {other}.** "
               + ("; ".join(why).capitalize() + ". " if why else "")
               + "A short run of recent games has predicted about as well as a coin flip"
               + (f" ({st_['reads']:,} {sport} reads)" if st_ else "")
               + "; the books' price and the earned chance have been the better guides. See below for why the "
                 "projection differs from his form.")
        return {"tone": "caution", "text": txt + _stake_line(earned_, p) + _timing_line(p, sport)}
    txt = f"**{side}.** " + ("; ".join(why).capitalize() + "" if why else "The model's side")
    if k is not None:
        txt += f", and his recent games agree ({k} of {len(vals)})" if k >= 3 else ""
    return {"tone": "ok", "text": txt + "." + _stake_line(earned_, p) + _timing_line(p, sport)}


def _timing_line(p: Dict, sport: str) -> str:
    """Nov 30 (capper item 3): bet early or no rush, from how this market has moved after our picks posted."""
    try:
        import bet_timing as BT
        t = BT.tag_for(sport, p.get("Market"))
    except Exception:                                           # noqa: BLE001
        return ""
    return f" {t}." if t else ""


def _stake_line(earned_, p: Dict) -> str:
    """Nov 30 (capper item 2): how much, at this price -- quarter Kelly on the earned chance (sportsbook prices only)."""
    if earned_ is None or p.get("Pickem") or p.get("RealPrice") is None:
        return ""
    try:
        import staking as SK
        t = SK.text(earned_, p.get("RealPrice"))
    except Exception:                                           # noqa: BLE001
        return ""
    return f" **{t}.**" if t else ""


def form_gap(p: Dict, blowout: Optional[str] = None, n: int = 7) -> Optional[str]:
    """Why the projection sits away from his recent average, when it does by 0.75+ (or 5%): his projected minutes, the
    matchup and the blowout risk -- the pieces the projection is built from."""
    vals = [float(v) for v in list(p.get("_values") or [])[:n] if v is not None]
    try:
        proj = float(p.get("Projection"))
    except (TypeError, ValueError):
        return None
    if len(vals) < 4:
        return None
    form = sum(vals) / len(vals)
    gap = proj - form
    if abs(gap) < max(0.75, 0.05 * abs(form)):
        return None
    why = []
    mins = [float(m) for m in list(p.get("_mins") or [])[:n] if m is not None]
    pm = p.get("_proj_min")
    if mins and pm is not None and abs(float(pm) - sum(mins) / len(mins)) >= 1.5:
        why.append(f"about {float(pm):.0f} minutes tonight vs {sum(mins) / len(mins):.0f} lately")
    f = p.get("_factor")
    if f is not None and abs(float(f) - 1) >= 0.03:
        why.append(f"tonight's defense {'gives up more' if float(f) > 1 else 'allows less'} than average to his "
                   f"position ({(float(f) - 1):+.0%})")
    try:
        bp = int(str(blowout or "").strip("🟥🟨🟩⬜ ").split("%")[0])
    except ValueError:
        bp = None
    if bp is not None and bp >= 50 and gap < 0:
        why.append(f"{bp}% blowout risk — starters can sit late")
    if not why:
        why.append("the model weighs his whole season, not only the last few games")
    return (f"Projection {abs(gap):.1f} {'below' if gap < 0 else 'above'} his recent form ({form:.1f} over his last "
            f"{len(vals)}): " + "; ".join(why) + ".")


def bar_chart(rows: List[Dict], line: Optional[float], projection: Optional[float], label: str,
              proj_label: str = "Projection", longshot: Optional[Tuple[float, str]] = None):
    """Nov 30 (owner): `longshot` = (rung, label) for the long shot picked on the card -- a third dotted line."""
    import altair as alt
    import pandas as pd
    df = pd.DataFrame(rows)
    if df.empty:
        return None
    order = list(df.sort_values("Order")["Game"])
    base = alt.Chart(df).encode(x=alt.X("Game:N", sort=order, title=None, axis=alt.Axis(labelAngle=0)))
    barsl = base.mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4, width={"band": 0.7}).encode(
        y=alt.Y("Value:Q", title=label, axis=alt.Axis(gridOpacity=0.12)),
        color=alt.Color("Cleared:N", scale=alt.Scale(domain=[True, False], range=[HB.BLUE, HB.GRAY_SOFT]),
                        legend=None),
        tooltip=[alt.Tooltip("Game:N"), alt.Tooltip("Value:Q", title=label),
                 alt.Tooltip("Cleared:N", title="Cleared tonight's line")])
    text = base.mark_text(dy=-8, fontSize=12, fontWeight="bold", color=HB.INK_SOFT).encode(
        y="Value:Q", text=alt.Text("Value:Q", format=".3~f"))
    layers = [barsl, text]
    if line is not None:
        ln = pd.DataFrame({"y": [line], "t": [f"Line {line:g}"]})
        layers.append(alt.Chart(ln).mark_rule(color=HB.GOLD, strokeDash=[6, 4], strokeWidth=2.5).encode(y="y:Q"))
        layers.append(alt.Chart(ln).mark_text(align="left", dx=-18, dy=-8, color=HB.GOLD, fontWeight="bold",
                                              fontSize=12).encode(y="y:Q", x=alt.datum(order[0], type="nominal"),
                                                                  text="t:N"))
    if projection is not None:
        txt = f"Projection {projection:g}" if proj_label == "Projection" else f"{proj_label} {projection:.1f}"
        pj = pd.DataFrame({"y": [projection], "t": [txt]})
        layers.append(alt.Chart(pj).mark_rule(color=HB.BLUE_SOFT, strokeDash=[2, 3], strokeWidth=1.5).encode(y="y:Q"))
        layers.append(alt.Chart(pj).mark_text(align="left", dx=-18, dy=-8, color=HB.BLUE_SOFT, fontSize=11.5).encode(
            y="y:Q", x=alt.datum(order[0], type="nominal"), text="t:N"))
    if longshot is not None and longshot[0] is not None:
        ls = pd.DataFrame({"y": [float(longshot[0])], "t": [longshot[1]]})
        layers.append(alt.Chart(ls).mark_rule(color=HB.TEAL, strokeDash=[1, 4], strokeWidth=2.5, strokeCap="round")
                      .encode(y="y:Q"))
        layers.append(alt.Chart(ls).mark_text(align="right", dx=18, dy=-8, color=HB.TEAL, fontWeight="bold",
                                              fontSize=12).encode(y="y:Q", x=alt.datum(order[-1], type="nominal"),
                                                                  text="t:N"))
    return alt.layer(*layers).properties(height=260)


def longshot_rung(r: Optional[Dict]) -> Optional[float]:
    """"10+ Assists" -> 10.0; None for a yes/no long shot (a double-double, an anytime TD) or no pick."""
    try:
        return float(str((r or {}).get("Bet") or "").split("+", 1)[0])
    except (TypeError, ValueError):
        return None


SLOT_NAME = {"G": "guards", "F": "forwards", "C": "centers", "PG": "point guards", "SG": "shooting guards",
             "SF": "small forwards", "PF": "power forwards", "QB": "quarterbacks", "RB": "running backs",
             "WR": "wide receivers", "TE": "tight ends", "D": "defensemen"}


POS_WORD = {"G": "Guard", "F": "Forward", "C": "Center", "PG": "Point guard", "SG": "Shooting guard",
            "SF": "Small forward", "PF": "Power forward", "GF": "Guard-forward", "FC": "Forward-center",
            "QB": "Quarterback", "RB": "Running back", "FB": "Fullback", "WR": "Wide receiver", "TE": "Tight end",
            "K": "Kicker", "P": "Punter", "LB": "Linebacker", "DL": "Defensive line", "DE": "Defensive end",
            "DT": "Defensive tackle", "CB": "Cornerback", "S": "Safety", "DB": "Defensive back",
            "D": "Defenseman", "LW": "Left wing", "RW": "Right wing"}


def pos_label(slot, sport: str = "") -> str:
    """Nov 30 (owner: "add the player's position to the game and player card ... who is playing what role"): his
    position as a word ("Guard", "Left wing"); "" when unknown. NHL's G is a goalie, basketball's a guard."""
    k = str(slot or "").strip().upper()
    if not k or k in ("NONE", "NAN"):
        return ""
    if k == "G" and sport == "NHL":
        return "Goalie"
    return POS_WORD.get(k, k)


def pos_short(slot) -> str:
    k = str(slot or "").strip().upper()
    return "" if k in ("", "NONE", "NAN") else k


def matchup_chip(factor, slot=None) -> Optional[Dict]:
    """Nov 25: tonight's defense against his position, from the matchup factor the projection already uses (what this
    defense allows his position vs the league average, this season blended with last). Words, not a letter grade:
    {"text", "tone": soft | tough | even}; None when there's no factor."""
    try:
        f = float(factor)
    except (TypeError, ValueError):
        return None
    if f != f:
        return None
    who = SLOT_NAME.get(str(slot or ""), "his position")
    pct = (f - 1) * 100
    if f >= 1.03:
        return {"text": f"{'Soft' if f >= 1.08 else 'Leans soft'} matchup · allows {pct:+.0f}% to {who}", "tone": "soft"}
    if f <= 0.97:
        return {"text": f"{'Tough' if f <= 0.92 else 'Leans tough'} matchup · allows {pct:+.0f}% to {who}",
                "tone": "tough"}
    return {"text": f"Even matchup · about league average vs {who}", "tone": "even"}


def minutes_rows(mins: List[float]) -> List[Dict]:
    vals = [v for v in list(mins or [])[:20] if v is not None][::-1]
    n = len(vals)
    return [{"Game": "Last" if n - i == 1 else f"{n - i} ago", "Order": i, "Minutes": float(v)}
            for i, v in enumerate(vals)]


def minutes_chart(rows: List[Dict], proj: Optional[float]):
    """His minutes, oldest left, against tonight's projected minutes (H2 blue bars, light-blue dotted rule)."""
    import altair as alt
    import pandas as pd
    df = pd.DataFrame(rows)
    if df.empty:
        return None
    order = list(df.sort_values("Order")["Game"])
    base = alt.Chart(df).encode(x=alt.X("Game:N", sort=order, title=None, axis=alt.Axis(labelAngle=0)))
    layers = [base.mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4, width={"band": 0.6}, color=HB.GRAY_SOFT).encode(
                  y=alt.Y("Minutes:Q", title="Minutes", axis=alt.Axis(gridOpacity=0.12)),
                  tooltip=[alt.Tooltip("Game:N"), alt.Tooltip("Minutes:Q", format=".1f")])]   # values on hover
    if proj is not None:
        pj = pd.DataFrame({"y": [proj], "t": [f"Tonight ~{proj:.0f}"]})
        layers.append(alt.Chart(pj).mark_rule(color=HB.BLUE_SOFT, strokeDash=[2, 3], strokeWidth=1.8).encode(y="y:Q"))
        layers.append(alt.Chart(pj).mark_text(align="left", dx=-18, dy=-8, color=HB.BLUE_SOFT, fontSize=11.5).encode(
            y="y:Q", x=alt.datum(order[0], type="nominal"), text="t:N"))
    return alt.layer(*layers).properties(height=170)


def _f(x) -> Optional[float]:
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return None if v != v else v


def read_bullets(p: Dict, bet: str = "") -> List[str]:
    """Nov 25 (owner: "the read can be more descriptive ... explain why form is 14.5, what the matchup percentage
    means"): the pick explained in plain bullets, from the same numbers the model used. Markdown strings."""
    import re
    side, line, mkt = p.get("Side") or "", _f(p.get("Line")), p.get("Market") or "the stat"
    vals = [v for v in (p.get("_values") or []) if v is not None]
    why = str(p.get("Why") or "")
    out: List[str] = []
    m = re.search(r"form (-?\d+(?:\.\d+)?)", why)
    form = float(m.group(1)) if m else None
    if form is not None:
        rel = "" if line is None else (f" — {abs(form - line):.1f} {'above' if form > line else 'below'} tonight's "
                                       f"line of {line:g}" if abs(form - line) >= 0.05 else " — right on tonight's line")
        out.append(f"**Recent form {form:g} {mkt}.** His average over his recent games, weighted so newer games count "
                   f"more (a game 4 back counts half as much as his last one)"
                   + (", including some of last season's games" if "incl. last season" in why else "") + f"{rel}.")
    elif vals:
        avg = sum(vals[:10]) / len(vals[:10])
        out.append(f"**Recent form:** {avg:.1f} {mkt} a game over his last {len(vals[:10])}.")
    fac = _f(p.get("_factor"))
    if fac is None:
        mm = re.search(r"matchup ([+-]\d+)%", why)
        fac = 1 + int(mm.group(1)) / 100 if mm else None
    if fac is not None:
        who = SLOT_NAME.get(str(p.get("_slot") or ""), "players at his position")
        pct = (fac - 1) * 100
        if abs(pct) < 0.5:
            out.append(f"**Matchup: even.** Tonight's defense allows about the league average to {who}, so the model "
                       "leaves his numbers as they are.")
        else:
            out.append(f"**Matchup {pct:+.0f}%.** Tonight's defense has allowed {abs(pct):.0f}% "
                       f"{'more' if pct > 0 else 'less'} than the league average to {who} this season (blended with "
                       f"last season early on), so the model moves his projection {'up' if pct > 0 else 'down'} "
                       f"{abs(pct):.0f}%.")
    pm = _f(p.get("_proj_min"))
    mins = [v for v in (p.get("_mins") or []) if v is not None][:10]
    if pm is not None and mins:
        avg_m = sum(mins) / len(mins)
        out.append(f"**Minutes: about {pm:.0f} tonight** vs {avg_m:.1f} a game lately. Minutes drive everything — "
                   "the projection is his rate per minute times the minutes he's expected to play.")
    proj = _f(p.get("Projection"))
    if proj is not None and line is not None:
        d = proj - line
        lean = "Over" if d > 0 else "Under"
        out.append(f"**Projection {proj:.1f} vs the line {line:g}** — {abs(d):.1f} {'above' if d > 0 else 'below'}, "
                   f"which is why the model leans **{lean}**. It's built from his form, minutes, the matchup and the "
                   "game's expected pace and score.")
    if line is not None and vals and side in ("Over", "Under"):
        out.append(f"**Track record vs this line:** {hit_text(vals, line, side, 10)} of his last "
                   f"{min(10, len(vals))} games would have cashed the {side}.")
    mc, ec = _f(p.get("ModelProb")), _f(p.get("_earned"))
    if mc is not None:
        out.append(f"**Model chance {mc:.0%}**" + (f", **earned chance {ec:.0%}** — the sportsbook's own chance plus the "
                                                  "part of the model's disagreement that its track record has earned. "
                                                  "When the two differ, trust the earned chance" if ec
                                                  is not None else "") + ".")
    verdict = {"🃏": "🃏 **Bet** — this pick type has passed testing on real results.",
               "🧪": "🧪 **Tracking** — a candidate rule we're testing with small stakes; not proven yet.",
               "Info": "**Info only** — shown for context; this kind of pick hasn't earned a bet."}
    short = None
    try:
        import game_previews as GP
        short = GP.earned_short(p) if str(bet or "").startswith("🧪") else None
    except Exception:                                           # noqa: BLE001
        short = None
    if short:
        pr = "" if short["price"] is None else f" at {short['price']:+.0f}"
        out.append(f"🧪 **Tracking, not a bet** — his pick type has a winning record, but this pick's earned chance "
                   f"({short['earned']:.0%}) doesn't clear the {short['needed']:.1%} it needs to break even{pr}. "
                   "We track it instead of betting it.")
    else:
        for k, v in verdict.items():
            if str(bet or "").startswith(k):
                out.append(v)
                break
    flags = why.split(" · ", 1)[1] if " · " in why else ""
    for f in [x.strip() for x in flags.split(";") if x.strip()]:
        out.append(f"ℹ️ {f}")
    for w in p.get("Warnings") or []:
        out.append(f"⚠️ {w}")
    if p.get("UseWhy"):
        out.append(f"**Use:** {p['UseWhy']}")
    return out


def extras_on() -> bool:
    """Nov 25: the newest card pieces (matchup chip, minutes chart) show only in the commercial layout -- a
    commercial deployment, or the owner previewing it -- until the owner promotes them."""
    try:
        import streamlit as st
        import nav_layout as NL
        return bool(NL.is_commercial(st.secrets.get("AUDIENCE", "owner"), st.session_state.get(NL.PREVIEW_KEY)))
    except Exception:                                           # noqa: BLE001
        return False


def _pct(x) -> str:
    try:
        return f"{float(x):.0%}"
    except (TypeError, ValueError):
        return "—"


def opponent(game, team) -> Optional[str]:
    """Nov 25: "Brooklyn Nets @ Milwaukee Bucks" + "Milwaukee Bucks" -> "Brooklyn Nets" (None when unsure)."""
    parts = [x.strip() for x in str(game or "").replace(" vs ", " @ ").split(" @ ")]
    t = str(team or "").strip().lower()
    if len(parts) != 2 or not t:
        return None
    a, b = parts
    if a.lower() == t or (t and t in a.lower()):
        return b
    if b.lower() == t or (t and t in b.lower()):
        return a
    return None


def long_shot_strip(p: Dict, sport: str, rows: Optional[List[Dict]] = None) -> Optional[Dict]:
    """💎 his value long shots tonight (the long-shot scan: +400 or longer, worth more than the price at the honest
    chance), every market, most probable first. Returns the one picked on the card (Nov 30: the chart draws it)."""
    import streamlit as st
    if rows is None:
        import today_visual as TV
        rows = TV.long_shots_for(sport, p.get("Player") or p.get("player"))
    if not rows:
        return None
    rows = [r for r in rows[:6] if r.get("Price") is not None]
    if not rows:
        return None
    # Nov 29 (owner): each long shot is a chip you can tap, with My Coach's grade; tapping one switches "His props
    # tonight" above to that market (when he has a prop in it on tonight's board)
    try:
        import log_ui as LU
        from datetime import datetime as _dt
        import pytz as _pz
        grade = LU.coach_grader(_dt.now(_pz.timezone("US/Eastern")).strftime("%Y-%m-%d"))
    except Exception:                                           # noqa: BLE001
        grade = None

    def _label(i):
        r = rows[i]
        g = grade(dict(r, sport=r.get("sport") or sport)) if grade else ""
        return (f"💎 {r.get('Bet')} {float(r['Price']):+.0f} · honest {float(r.get('Honest chance') or 0):.0%}"
                + (f" · {g.split(' · ')[0]}" if g and g != "—" else "") + (" · ✅" if r.get("tested") else ""))
    name = str(p.get("Player") or p.get("player") or "")
    import today_visual as _TV
    ctx = (st.session_state.get("_pc_props_ctx") or {}).get(_TV._norm(name)) or {}
    k = f"ls_strip_{sport}_{_TV._norm(name).replace(' ', '_')}"

    def _switch():
        i = st.session_state.get(k)
        if i is None or not ctx.get("key"):
            return
        lbl = (ctx.get("labels") or {}).get(rows[i].get("Market"))
        if lbl:
            st.session_state[ctx["key"]] = lbl
    st.markdown(f'<div style="margin:2px 0 0;"><span style="color:{HB.GOLD};font-weight:700;font-size:13px;">'
                f'Long shots tonight</span></div>', unsafe_allow_html=True)
    i = st.pills("Long shots tonight", list(range(len(rows))), format_func=_label, key=k, on_change=_switch,
                 label_visibility="collapsed")
    if i is not None:
        mk = rows[i].get("Market")
        if (ctx.get("labels") or {}).get(mk) and ctx.get("key"):
            st.caption(f"Showing his {mk} prop above.")
        else:
            st.caption(f"He has no {mk} prop on tonight's board to switch to — the full alt ladder is lower on the card.")
    st.caption("Alternate lines priced +400 or longer where the honest (tail-corrected) chance is better than the price "
               "says. Most long shots lose — small stakes. The letter is My Coach's grade; ✅ tested = a market whose "
               "long shots have made money in testing. Tap one to switch his prop above.")
    log_long_shots(rows[:6], p, sport)
    return rows[i] if i is not None and 0 <= i < len(rows) else None


def log_long_shots(rows: List[Dict], p: Dict, sport: str) -> None:
    """Nov 29 (owner: "there is no way to log the Long shots tonight" from the card): tick his long shots and log them
    -- the same log box as the Long Shots page (My Coach's grade first, singles or a parlay), owner build only."""
    import streamlit as st
    try:
        import components as C
        if not C.is_owner():
            return
        rows = [r for r in rows if r.get("Price") is not None and r.get("pick")]
        if not rows:
            return
        import log_ui as LU
        import pytz
        from datetime import datetime
        name = str(p.get("Player") or p.get("player") or "").lower().replace(" ", "_")
        key = f"pcls_{sport}_{name}"
        with st.expander(f"📝 Log his long shots ({len(rows)})", expanded=False):
            lab = [f"{r.get('Bet')} {float(r['Price']):+.0f}" + (" ✅" if r.get("tested") else "") for r in rows]
            sel = st.multiselect("Long shots to log", list(range(len(rows))), format_func=lambda i: lab[i],
                                 key=f"{key}_pick", placeholder="Choose the ones you placed")
            day = datetime.now(pytz.timezone("US/Eastern")).strftime("%Y-%m-%d")
            LU.panel([dict(rows[i], sport=rows[i].get("sport") or sport) for i in sel], key, day, tag="long-shot")
    except Exception:                                           # noqa: BLE001 -- the card never breaks on this
        pass


def injury_note(p: Dict, sport: str, status=None) -> str:
    """Nov 25 (PropSeason scrub): what tonight's ESPN injury report says about him, checked when the card opens."""
    try:
        import injury_check as IC
        if status is None and not IC.covered(sport) and sport in IC.LEAGUES:
            return "ℹ️ No injury report exists for college games — check his status before betting."
        state = p.get("_inj") or (status or IC.status)(sport, p.get("Player") or p.get("player"))
    except Exception:                                           # noqa: BLE001
        return ""
    if state == "out":
        return "🚑 Out tonight on the injury report — this pick won't play. Don't bet it."
    if state == "questionable":
        return "⚠️ Questionable tonight on the injury report — check the news before betting."
    return ""


def from_row(r: Dict) -> Dict:
    """Nov 24: a saved pick row (Today's best, the college props section, a long shot) in the board-play shape the
    card reads. Board plays pass through unchanged."""
    if r.get("Player") and "Side" in r:
        return r
    use = ("💰 " if r.get("money") else "") + ("🔒 " if r.get("lock") else "") + str(r.get("use") or "")
    return {"Player": r.get("player") or r.get("Player"), "PlayerId": r.get("pid"), "Team": r.get("team") or r.get("Team"),
            "Opp": opponent(r.get("game"), r.get("team") or r.get("Team")), "Time": r.get("time"), "Side": r.get("side"), "Line": r.get("line"),
            "Market": r.get("market") or r.get("Market"), "RealPrice": r.get("price"),
            "Projection": r.get("projection") if r.get("projection") is not None else r.get("Projection"),
            "ModelProb": r.get("raw_chance") if r.get("raw_chance") is not None else r.get("chance"),
            "_earned": r.get("earned"), "_values": r.get("values") or [], "Why": r.get("why"),
            "Warnings": r.get("warnings") or [], "Use": use.strip(), "Game": r.get("game"),
            "_mins": r.get("mins") or [], "_proj_min": r.get("proj_min"), "_factor": r.get("factor"),
            "_slot": r.get("slot"), "_inj": r.get("_inj"),
            "_team_id": r.get("team_id"), "_opp_id": r.get("opp_id"), "MarketKey": r.get("market_key")}


def picker(rows, sport_of, key: str, label: str = "🔎 Open a player card") -> None:
    """A 'pick a player' box over a list of rows; the chosen one opens as a card right under it."""
    import streamlit as st
    rows = [r for r in rows or [] if (r.get("Player") or r.get("player"))]
    if not rows:
        return
    def _name(i):
        c = from_row(rows[i])
        ln = c.get("Line")
        return (f"{c.get('Player')} — {c.get('Side') or ''} {'' if ln is None else f'{ln:g}'} {c.get('Market') or ''}"
                f" ({c.get('Time') or ''})")
    i = st.selectbox(f"{label} ({len(rows)})", [None] + list(range(len(rows))), key=key,
                     format_func=lambda i: "Pick a player…" if i is None else _name(i))
    if i is None:
        return
    import game_previews as GP
    c, sp = from_row(rows[i]), sport_of(rows[i])
    with st.container(border=True):
        render(c, sp, bet=GP.prop_bet(sp, str(c.get("Use") or ""), c))


def implied(price) -> Optional[float]:
    try:
        a = float(price)
    except (TypeError, ValueError):
        return None
    if -100 < a < 100:
        return None
    return 100 / (a + 100) if a > 0 else -a / (-a + 100)


def td_tonight(p: Dict, price) -> str:
    """Dec 6 (owner: "everyone is a Yes for tonight Anytime TD"): a yes-only market has no side to pick, so the header
    shows his chance to score against the price's own chance -- never a gold "Yes" that reads like a pick."""
    ch = _f(p.get("ModelProb") if p.get("ModelProb") is not None else p.get("Chance"))
    imp = implied(price)
    top = f"{ch:.0%} to score" if ch is not None else "To score"
    sub = (p.get("Market") or "") + (f" · {float(price):+.0f}" if price is not None else "") + (
        f" (the price says {imp:.0%})" if imp is not None else "")
    return (f'<div style="color:{HB.INK};font-size:24px;font-weight:800;">{top}</div>'
            f'<div style="color:{HB.INK};font-size:14px;">{sub}</div>'
            f'<div style="color:{HB.INK_SOFT};font-size:12px;">information, not a pick</div>')


def render(p: Dict, sport: str, bet: str = "", kpis: Optional[List[Dict]] = None,
           extras: Optional[bool] = None, window: int = 10) -> None:
    """One board play (Best Bets' row) as a card. `extras` (default: the commercial layout only) adds the matchup
    chip and the minutes chart."""
    import streamlit as st
    import components as C
    side, line = p.get("Side") or "", p.get("Line")
    vals = list(p.get("_values") or [])
    price = p.get("RealPrice")
    extras = extras_on() if extras is None else extras
    mc = matchup_chip(p.get("_factor"), p.get("_slot")) if extras else None
    mchip = "" if not mc else " " + HB.chip(mc["text"], {"soft": HB.BLUE}.get(mc["tone"], HB.GRAY))
    try:                                                        # Nov 27 (owner): the coach's grade up top
        coach_mid = coach_html(coach_grade(p, sport))
    except Exception:                                           # noqa: BLE001 -- the card never breaks on it
        coach_mid = ""
    lean_off = no_lean(p, bet)
    tr = trend(vals, line, side) if not lean_off else None
    tchip = "" if not tr else " " + HB.chip(tr["text"], {"agree": HB.BLUE, "against": HB.GOLD}.get(tr["tone"], HB.GRAY))
    try:
        import game_previews as _GPB
        _blow = _GPB.game_blowouts(sport, [p.get("Game")]).get(p.get("Game"))
    except Exception:                                           # noqa: BLE001
        _blow = None
    if lean_off:
        g = lean_gap(p.get("Projection"), line)
        tonight = (f'<div style="color:{HB.GRAY};font-size:26px;font-weight:800;">No lean</div>'
                   f'<div style="color:{HB.INK};font-size:14px;">{p.get("Market") or ""} · projection '
                   f'{float(p["Projection"]):.1f} vs {line:g}</div>')
    else:
        tonight = None
    if side == "Yes" and line is None:                          # Dec 6 (owner: "everyone is a Yes for Anytime TD")
        tonight = td_tonight(p, price)
    head = (f'<div style="background:linear-gradient(110deg,{HB.NAVY},{HB.SLATE});border:1px solid {HB.EDGE};'
            f'border-radius:14px;padding:16px 20px;margin:4px 0 10px;">'
            f'<div style="display:flex;justify-content:space-between;align-items:flex-start;gap:12px;flex-wrap:wrap;">'
            f'<div><div style="color:{HB.INK};font-size:22px;font-weight:800;line-height:1.15;">{p.get("Player")}</div>'
            f'<div style="color:{HB.INK_SOFT};font-size:13.5px;margin-top:3px;">{sport} · '
            + (f'<b style="color:{HB.INK};">{pos_label(p.get("_slot"), sport)}</b> · ' if pos_label(p.get("_slot"), sport) else "")
            + f'{p.get("Team") or ""}'
            f' vs {p.get("Opp") or p.get("Versus") or ""} · {p.get("Time") or ""}</div>'
            f'<div style="margin-top:9px;display:flex;gap:6px;flex-wrap:wrap;">{HB.bet_chip(bet or "Info only")}'
            + (f' {HB.chip(str(p.get("_use") or p.get("Use")), HB.BLUE)}' if (p.get("_use") or p.get("Use")) else "")
            + mchip + tchip + f'</div></div>' + coach_mid +
            f'<div style="text-align:right;"><div style="color:{HB.INK_SOFT};font-size:12px;letter-spacing:.06em;">'
            f'TONIGHT</div>'
            + (tonight or (f'<div style="color:{HB.GOLD};font-size:26px;font-weight:800;">{side} '
                           f'{"" if line is None else f"{line:g}"}</div><div style="color:{HB.INK};font-size:14px;">'
                           f'{p.get("Market") or ""}' + (f' · {float(price):+.0f}' if price is not None else "")
                           + '</div>'))
            + '</div></div></div>')
    st.markdown(head, unsafe_allow_html=True)
    src = from_row_note(p, st.session_state.get(FROM_ROW_KEY))
    if src:
        st.info(src)
    try:                                                        # Nov 30 (owner): one line that reconciles the card
        _v = None if lean_off else verdict(p, sport)
        if _v:
            {"pass": st.error, "caution": st.warning}.get(_v["tone"], st.success)(_v["text"])
    except Exception:                                           # noqa: BLE001 -- the card never breaks on it
        pass
    note = injury_note(p, sport)
    if note:
        (st.error if note.startswith("🚑") else st.info if note.startswith("ℹ️") else st.warning)(note)
    ls_pick = None
    if extras:                                                  # Nov 25 (owner): his long shots, right under the header
        try:
            ls_pick = long_shot_strip(p, sport)
        except Exception:                                       # noqa: BLE001
            ls_pick = None
    C.kpi_row(kpis or [
        {"icon": "📐", "value": "—" if p.get("Projection") is None else f"{float(p['Projection']):g}",
         "label": "Projection"},
        {"icon": "🧮", "value": _pct(p.get("_earned")), "label": "Earned chance (read this one)"},
        {"icon": "🎯", "value": _pct(p.get("ModelProb")), "label": "Model alone"},
        {"icon": "5️⃣", "value": hit_text(vals, line, side, 5), "label": "Last 5 vs this line"},
        {"icon": "🔟", "value": hit_text(vals, line, side, 10), "label": "Last 10 vs this line"},
    ])
    try:
        _fg = form_gap(p, _blow)
        if _fg:
            st.caption("📐 " + _fg)
    except Exception:                                           # noqa: BLE001
        pass
    if lean_off:
        st.caption(f"No lean: the projection is within a hair of the line, so the {side} shown is a coin flip — the "
                   "tiles and bars still count his games against the line for that side.")
    rows = bars(vals, line, side, window)                     # Nov 25: the card's L5 / L10 / L20 filter
    # Nov 30 (owner): the long shot picked above gets its own dotted line -- when it's in the market the bars show
    ls_line = None
    if ls_pick and str(ls_pick.get("Market") or "") == str(p.get("Market") or ""):
        _rung = longshot_rung(ls_pick)
        if _rung is not None:
            try:
                ls_line = (_rung, f"💎 {ls_pick.get('Bet')} {float(ls_pick['Price']):+.0f}")
            except (TypeError, ValueError, KeyError):
                ls_line = (_rung, f"💎 {ls_pick.get('Bet')}")
    ch = bar_chart(rows, line, p.get("Projection"), p.get("Market") or "Value", longshot=ls_line)
    if ch is not None:
        st.altair_chart(ch, width="stretch", key=f"pc_{p.get('PlayerId')}_{p.get('Market')}")
        if line is None:
            st.caption(f"His last {len(rows)} games (no book line posted tonight). **Light-blue dotted** = the model's "
                       "projection.")
        else:
            st.caption(f"His last {len(rows)} games against tonight's line — **blue** cleared it for the {side}, "
                       f"**slate** didn't. **Gold dashed** = the line; **light-blue dotted** = the model's projection"
                       + (f"; **teal dotted** = the long shot you picked ({ls_line[1].replace('💎 ', '')}, "
                          f"{hit_text(vals, ls_line[0] - 0.5, 'Over')} of his recent games got there)" if ls_line else "")
                       + f". All {len(vals)} recent games: {hit_text(vals, line, side)}.")
    else:
        st.caption("His game-by-game bars appear after the board's next hourly rebuild (they're attached as the board "
                   "is built).")
    if extras:
        try:
            mrows = minutes_rows(list(p.get("_mins") or [])[:window])
            mch = minutes_chart(mrows, p.get("_proj_min")) if mrows else None
            if mch is not None:
                st.altair_chart(mch, width="stretch", key=f"pcm_{p.get('PlayerId')}_{p.get('Market')}")
                st.caption("His minutes in the same games" + (" — **light-blue dotted** = the minutes the model "
                           "projects tonight." if p.get("_proj_min") is not None else ".")
                           + " Fewer minutes than usual is the most common reason an Over misses.")
        except Exception:                                       # noqa: BLE001 -- the card never breaks on an extra
            pass
    why = [x for x in (p.get("Why"), p.get("UseWhy")) if x]
    warn = p.get("Warnings") or []
    st.markdown("**The read**")
    bullets = []
    if extras:                                                  # Nov 25: the explained read (commercial preview)
        try:
            bullets = read_bullets(p, bet)
        except Exception:                                       # noqa: BLE001
            bullets = []
    if bullets:
        st.markdown("\n".join("- " + b for b in bullets))
    else:
        st.markdown("  \n".join(["• " + str(w) for w in why] + ["⚠️ " + str(w) for w in warn]) or "—")
        try:                                                    # Nov 25: the earned-chance rule, live everywhere
            import game_previews as GP
            sh = GP.earned_short(p) if str(bet or "").startswith("🧪") else None
            if sh:
                st.caption(f"🧪 Tracking, not a bet: its earned chance ({sh['earned']:.0%}) doesn't clear the "
                           f"{sh['needed']:.1%} its price needs to break even.")
        except Exception:                                       # noqa: BLE001
            pass
    # Dec 11 (owner, "please check placement on the players tab as well"): the log box sits right under the read --
    # decide and log on one screen -- not at the bottom under the context, matchup, news and long shots
    try:                                                        # Nov 25: log it from the card (owner build only)
        log_box(p, sport)
    except Exception:                                           # noqa: BLE001 -- the card never breaks on the log box
        pass
    if extras:                                                  # Nov 25 (owner): the Players tab's context, merged in
        try:
            import player_context as PCX
            PCX.render(p, sport)
        except Exception:                                       # noqa: BLE001 -- the card never breaks on context
            pass
    if extras:                                                  # Nov 26: what tonight's defense allowed to his role
        try:
            import role_history as RH
            RH.render(p, sport)
        except Exception:                                       # noqa: BLE001
            pass
        try:                                                    # Nov 26: NFL zones -- where his targets go
            import nfl_zones as NZ
            NZ.render(p, sport)
        except Exception:                                       # noqa: BLE001
            pass
    if extras:                                                  # Nov 26 (owner): the day's news on the player card
        try:
            import news as NW
            NW.render_player(sport, p.get("Player") or "", p.get("Team"))
        except Exception:                                       # noqa: BLE001 -- news never breaks the card
            pass
    if extras:                                                  # Nov 25 (owner): Long shots / Alt-line hit rates, merged in
        try:
            import alt_hits as AH
            AH.card_section(p, sport)
        except Exception:                                       # noqa: BLE001
            pass
    try:
        import game_previews as GP
        blow = GP.game_blowouts(sport, [p.get("Game")]).get(p.get("Game"), "—")
        st.caption(f"**Game:** {p.get('Game')} · Blowout risk {blow} — starters can sit late in a blowout, which "
                   "hurts Overs and helps Unders.")
    except Exception:                                           # noqa: BLE001
        pass


# --------------------------------------------------------------------------- My Coach's grade in the header (Nov 27)
# Owner, Nov 27: "put the My Coach Grade in the blank space between Player and tonight? Right now the grade only shows up
# when I click log it and it is all the way down the bottom. this takes too long when trying to make quick decisions."
# The same check the log box runs (coach.ticket_check on this one pick, as a single, against your Bet Log and your
# limits), shown before you tick anything. Owner build only, like the log box -- it reads your Bet Log.
COACH_COLOR = {"A": HB.WIN, "B": HB.WIN, "C": HB.GOLD, "D": HB.GOLD, "F": HB.LOSS, "T": HB.TEAL}
COACH_SHORT = {"A": "Good bet — your normal stake", "B": "Fine — one thing to watch", "C": "Shaky — halve the stake",
               "D": "Fix the red flag first", "F": "Don't place it", "T": "Test pick — small stake"}


def _coach_bets():
    import streamlit as st

    @st.cache_data(ttl=60, show_spinner=False)
    def bets():
        import betlog as B
        return B.list_bets()
    return bets()


FROM_ROW_KEY = "_pc_from_row"
FROM_ROW_TTL = 900


def from_row_note(p: Dict, src: Optional[Dict]) -> str:
    """Nov 29 (owner: Best prices graded Charles Bassey B, his card D): a card opened from a Best prices row shows that
    row's exact bet -- its line, book and price, with the same coach grade the table gave -- next to the card's own
    grade, which is his main line at your book's price. "" when this card didn't come from such a row."""
    import time
    if not src or time.time() - float(src.get("at") or 0) > FROM_ROW_TTL:
        return ""
    def _n(x):
        return " ".join(str(x or "").lower().replace(".", "").split())
    if _n(src.get("player")) != _n(p.get("Player")):
        return ""
    txt = (f"**From Best prices:** {src.get('bet')} at {src.get('book')} {float(src.get('price')):+.0f}"
           + (f" · model {float(src['model']):.0%}" if src.get("model") is not None else "")
           + (f" · **Coach {src['coach']}**" if src.get("coach") else ""))
    same = (src.get("market") == p.get("Market") and src.get("side") == p.get("Side")
            and src.get("line") is not None and p.get("Line") is not None
            and float(src["line"]) == float(p["Line"]))
    rp = p.get("RealPrice")
    here = "this line" if same else f"his main line ({p.get('Side') or ''} {p.get('Line')} {p.get('Market') or ''})"
    txt += (f". The grade on the card above is {here}"
            + (f" at your book's price ({float(rp):+.0f})" if rp is not None else " at your book's price")
            + " — a different price, so the grade can differ.")
    import components as C
    return C.money_md(txt)


def coach_grade(p: Dict, sport: str, bets=None, tag_records_for=None) -> Optional[Dict]:
    """coach.ticket_check for this pick alone (a single, no stake yet), or None off the owner build / no gradable pick."""
    import components as C
    if bets is None and not C.is_owner():
        return None
    it = log_item(p, sport)
    if it is None:
        return None
    if it.get("price") is None:
        # Nov 27 (owner): a pick with no price at your book was graded B ("no live price to check") -- grade it at the
        # best price elsewhere when there is one, and say plainly when there's none
        alt = next((p.get(k) for k in ("Price", "Odds", "best_price") if p.get(k) not in (None, "", "—")), None)
        try:
            it = dict(it, price=float(alt)) if alt is not None else it
        except (TypeError, ValueError):
            pass
        if it.get("price") is None:
            return {"grade": "—", "no_price": True, "flags": [], "legs": [{}],
                    "chance": it.get("chance")}
    import coach as CO
    import pytz
    from datetime import datetime
    if tag_records_for is None:
        import log_ui as LU
        tag_records_for = LU._tag_records
    day = datetime.now(pytz.timezone("US/Eastern")).strftime("%Y-%m-%d")
    return CO.ticket_check([it], "Singles", 0, 0, None, _coach_bets() if bets is None else bets, day,
                           tag_records_for=tag_records_for)


def coach_reason(chk: Dict) -> str:
    """The one line that decides it: the first red flag, else the first caution, else the leg's own why."""
    for lv in ("red", "amber", "test", "ok"):
        for l, msg in chk.get("flags") or []:
            if l == lv:
                return str(msg).split(": ", 1)[-1] if lv in ("red", "amber") else str(msg)
    legs = chk.get("legs") or [{}]
    return str(legs[0].get("why") or "").split(";")[0]


def coach_html(chk: Optional[Dict]) -> str:
    if not chk:
        return ""
    if chk.get("no_price"):
        ch = chk.get("chance")
        return (f'<div style="flex:1;min-width:200px;max-width:380px;display:flex;gap:12px;align-items:center;'
                f'border-left:3px solid {HB.GRAY};padding:2px 0 2px 12px;">'
                f'<div style="color:{HB.GRAY};font-size:34px;font-weight:800;line-height:1;">—</div>'
                f'<div><div style="color:{HB.INK_SOFT};font-size:12px;letter-spacing:.06em;">MY COACH</div>'
                f'<div style="color:{HB.INK};font-size:14px;font-weight:700;">No price posted yet</div>'
                f'<div style="color:{HB.INK_SOFT};font-size:12.5px;line-height:1.35;">Can\'t grade it until a book '
                f'prices it' + (f' — the model gives it {float(ch):.0%}' if ch is not None else '') + '.</div></div></div>')
    g = chk["grade"]
    col = COACH_COLOR.get(g, HB.GRAY)
    why = coach_reason(chk)
    short = COACH_SHORT.get(g, "")
    if g in ("D", "F") and why.startswith("Skip"):              # the pick itself is the red flag, not your limits
        short, why = "Skip this one", why[len("Skip — "):] if why.startswith("Skip — ") else why
    why = why if len(why) <= 120 else why[:117].rstrip() + "…"
    import html as _h
    why = _h.escape(why).replace("$", "&#36;")                 # a $ would start math in the markdown
    return (f'<div style="flex:1;min-width:200px;max-width:380px;display:flex;gap:12px;align-items:center;'
            f'border-left:3px solid {col};padding:2px 0 2px 12px;">'
            f'<div style="color:{col};font-size:34px;font-weight:800;line-height:1;">{g}</div>'
            f'<div><div style="color:{HB.INK_SOFT};font-size:12px;letter-spacing:.06em;">MY COACH</div>'
            f'<div style="color:{HB.INK};font-size:14px;font-weight:700;">{short}</div>'
            f'<div style="color:{HB.INK_SOFT};font-size:12.5px;line-height:1.35;">{why}</div></div></div>')


def log_item(p: Dict, sport: str) -> Optional[Dict]:
    """The card's pick as a log_ui item (the same shape the boards' tick boxes log), or None when it can't be graded
    (no player, side or line -- e.g. a King of the Court read)."""
    side, line = p.get("Side"), p.get("Line")
    if not p.get("Player") or side not in ("Over", "Under") or line is None:
        return None
    chance = p.get("_earned") if p.get("_earned") is not None else p.get("ModelProb")
    return {"sport": sport, "kind": "Prop", "player": p.get("Player"), "pid": p.get("PlayerId"),
            "market": p.get("Market"), "side": side, "line": line, "game": p.get("Game"),
            "price": p.get("RealPrice"), "book": p.get("RealPriceBook") or p.get("PricedAt"),
            "chance": None if chance is None else float(chance),
            "pick": f"{p.get('Player')} {p.get('Market')} {side} {float(line):g}"}


def log_box(p: Dict, sport: str) -> None:
    """Owner build only (Nov 25, owner: "the ability to log bets straight from the player card ... an owner platform
    option but not discord user"): tick and log this pick with the usual log panel."""
    import streamlit as st
    import components as C
    if not C.is_owner():
        return
    it = log_item(p, sport)
    if it is None:
        return
    import log_ui as LU
    import pytz
    from datetime import datetime
    k = f"pclog_{p.get('PlayerId') or p.get('Player')}_{p.get('Market')}_{p.get('Side')}_{p.get('Line')}"
    if st.checkbox(f"📝 Log {it['pick']}", key=f"{k}_tick", help="Only you see this. The price, stake and real / "
                   "tracking choice are in the box that opens."):
        LU.panel([it], f"{k}_panel", datetime.now(pytz.timezone("US/Eastern")).strftime("%Y-%m-%d"),
                 tag=f"{str(sport).lower()}-props")
