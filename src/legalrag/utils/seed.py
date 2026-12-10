"""Deterministic random seed setup."""

from __future__ import annotations

import random


def set_seed(seed: int) -> None:
    """Set seeds for Python and installed numerical frameworks."""
    random.seed(seed)
    try:
        import numpy
    except ImportError:
        pass
    else:
        numpy.random.seed(seed)
    try:
        import torch
    except ImportError:
        return
    torch.manual_seed(seed)
