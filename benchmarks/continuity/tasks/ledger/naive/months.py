"""Sums for each month."""
import itertools


def by_month(rows):
    """``[(month, cents)]``, the oldest month first."""
    return [(month, sum(cents for _, cents in group)) for month, group in itertools.groupby(rows, lambda row: row[0][:7])]
