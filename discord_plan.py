"""
discord_plan.py -- what the bots may post to the members' Discord (Dec 3, owner: "The constant edge posts are flooding
my channel. Perhaps we can have the edge reports populate in a folder on the platform itself and users can go view
them there" -> alerts off Discord, one daily card, and a weekly recap on Tuesday morning).

  ALLOWED       the only automatic posts: the morning 🔥 Hot Tickets card (one message, yesterday's record inside it)
                and the Tuesday-morning weekly recap (weekly_recap.py).
  everything else -- 💲 price-edge and 🚑 ruled-out alerts, the Analyst Desk's per-sport cards and recaps, King of the
                Court, the community picks / results / line-move posts, the separate Hot Tickets recap -- stays on the
                site: alerts on the 📡 Edge reports page (alerts.FEED_KEY), the rest on their own pages.
Buttons an owner presses on a page (the Analyst Desk, the brief) are not automatic and are not gated here.
To bring a post back, add its kind to ALLOWED.
"""
ALLOWED = frozenset({"hot_tickets", "weekly_recap"})


def allowed(kind: str) -> bool:
    return kind in ALLOWED
