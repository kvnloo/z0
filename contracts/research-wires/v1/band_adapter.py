"""open-healthspan coarse band adapter.

Turns a resolved week's plan counts (what Limitless or Metron may hand over: integers only) into the two
fields open-healthspan's `ohs.share.v1` takes from a plan: `goals_planned` and `progress_band`.
open-healthspan keeps ownership of the rest of the share (group, member, alias, week, opt-in) and of the
week logic; this adapter only reproduces its coarse rule so no raw telemetry has to cross:

    percent = round(100 * done / (done + missed))   # JS Math.round: halves round up; unknown never counts
    band    = floor(percent / 5) * 5                # 0, 5, ... 100

Returns None (no share) unless the week is fully resolved: pending == 0 and done + missed > 0.
"""

FIELDS = ("goals_planned", "progress_band")


def _count(name, v, lo=0):
    if isinstance(v, bool) or not isinstance(v, int) or v < lo:
        raise ValueError(f"{name} must be an integer >= {lo}")
    return v


def progress_band(percent):
    if percent is None:
        return None
    return int(max(0, min(100, percent)) // 5 * 5)


def plan_completion_band(done, missed, unknown=0, pending=0, goals_planned=1):
    done, missed, unknown, pending = (_count("done", done), _count("missed", missed),
                                      _count("unknown", unknown), _count("pending", pending))
    goals = _count("goals_planned", goals_planned, 1)
    if goals > 7:
        raise ValueError("goals_planned must be 1-7")
    resolved = done + missed
    if pending or not resolved:
        return None
    percent = min(100, (200 * done + resolved) // (2 * resolved))
    return {"goals_planned": goals, "progress_band": progress_band(percent)}
