"""Demand history — where and when deliveries appear, fed back to riders.

The raw history lives in ``deliveries`` already (pickup coordinates + the time
the booking was made). This module derives the aggregate on top of it: a
recency-weighted count per geohash cell per (day-of-week, hour) slot, rebuilt
nightly, and read back by the rider app as a heatmap of busy areas.
"""
