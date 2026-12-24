"""Numbers and dates as short text. Sizes count in thousands, like the speed limits in the settings."""

import time


def size(count: float) -> str:
    if count <= 0:
        return "–"
    for unit in ("B", "KB", "MB"):
        if count < 1000:
            return f"{count:.0f} {unit}"
        count /= 1000
    return f"{count:.1f} GB" if count < 1000 else f"{count / 1000:.1f} TB"


def speed(per_second: float) -> str:
    if per_second < 1000:
        return "–"
    mega = per_second / 1_000_000
    return f"{mega:.1f} MB/s" if mega >= 1 else f"{per_second / 1000:.0f} KB/s"


def age(unix: int | None) -> str:
    if not unix:
        return "–"
    hours = max(0, int(time.time() - unix) // 3600)
    if hours < 48:
        return f"{hours}h"
    days = hours // 24
    return f"{days}d" if days < 730 else f"{days // 365}y"


def bar(progress: float, width: int = 16) -> str:
    filled = int(min(max(progress, 0), 1) * width)
    return "━" * filled + "─" * (width - filled) + f" {int(progress * 100):3d}%"
