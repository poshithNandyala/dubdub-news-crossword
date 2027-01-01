"""Optional bounded retry for a tight word pool. The original benchmark calls search directly."""

from .layout import search


def search_with_fallback(
    pool, seed=0, keep=10, minimum_per_topic=2, first_limit=500, retry_limit=12000
):
    """Return layouts and a log. Empty results mean search missed, not an impossibility proof."""
    log = []
    for revised, limit in [(True, first_limit), (False, retry_limit)]:
        fills, visited = search(
            pool,
            seed=seed,
            node_limit=limit,
            keep=keep,
            minimum_per_topic=minimum_per_topic,
            diversify=revised,
        )
        log.append(
            dict(
                mode="revised" if revised else "plain",
                cap=limit,
                visited=visited,
                found=len(fills),
            )
        )
        if fills:
            return fills, log
    return [], log
