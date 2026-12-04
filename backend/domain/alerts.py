def peak_window(timestamps, window_minutes):
    """Count (end-window, end] at each event, including tied timestamps."""
    left = peak = 0
    for right, timestamp in enumerate(timestamps):
        while timestamps[left] <= timestamp - window_minutes * 60:
            left += 1
        peak = max(peak, right - left + 1)
    return peak


def eligible(priority, policy):
    return policy != "muted" and (policy == "always_eligible" or priority == "P1")
