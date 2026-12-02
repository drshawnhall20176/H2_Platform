"""Dec 2: a live H2 DMV Daily draft (dmv_daily.draft) -- public sports facts only."""
import dmv_daily as DMV
d = DMV.draft()
print("TITLE:", d["title"])
print(d["body"])
