"""Dispatch recommendation engine.

Turns the fleet's live AI-classified status into an actionable
recommendation for the shovel operator: which dumper to send next, and
which ones need attention before they can be dispatched. This is the
"so what do I actually do" layer on top of raw status visibility."""


def build_recommendation(latest_readings):
    connected = [r for r in latest_readings if r["connected"]]

    optimal = [r for r in connected if r["status"] == "OPTIMAL"]
    overloaded = [r for r in connected if r["status"] == "OVERLOADED"]
    under_loaded = [r for r in connected if r["status"] == "UNDER_LOADED"]
    empty = [r for r in connected if r["status"] == "EMPTY"]

    # Next to dispatch: an OPTIMAL dumper, highest fill first (closest to a
    # full, efficient haul without tipping into overload).
    optimal_sorted = sorted(optimal, key=lambda r: -r["fill_percent"])
    next_to_dispatch = optimal_sorted[0]["dumper_id"] if optimal_sorted else None

    # Approaching optimal soon — useful for the operator to plan the queue.
    approaching = sorted(
        [r for r in under_loaded if r["fill_percent"] >= 45],
        key=lambda r: -r["fill_percent"],
    )

    priority_queue = sorted(connected, key=lambda r: -r["fill_percent"])

    return {
        "next_to_dispatch": next_to_dispatch,
        "hold_for_correction": [r["dumper_id"] for r in overloaded],
        "approaching_optimal": [r["dumper_id"] for r in approaching[:3]],
        "still_loading": [r["dumper_id"] for r in empty + under_loaded if r["fill_percent"] < 45],
        "priority_queue": [r["dumper_id"] for r in priority_queue],
        "fleet_counts": {
            "optimal": len(optimal),
            "overloaded": len(overloaded),
            "under_loaded": len(under_loaded),
            "empty": len(empty),
            "offline": len(latest_readings) - len(connected),
        },
    }
