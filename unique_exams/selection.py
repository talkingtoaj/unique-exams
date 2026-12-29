"""Sample a batch of distinct question combinations for matching templates."""

import math
import random


def sample_choices(section_sizes: list[int], count: int) -> list[list[int]]:
    """Return one zero-based alternative index per section for each exam."""
    if not section_sizes or any(size < 1 for size in section_sizes):
        raise ValueError("Each exam needs at least one section with alternatives.")

    capacity = math.prod(section_sizes)
    if not 1 <= count <= capacity:
        raise ValueError(
            f"Requested {count} exams. This template supports between 1 and "
            f"{capacity} distinct question combinations."
        )

    # Number the combinations instead of building the full Cartesian product.
    # Each section acts like a digit with as many values as it has alternatives.
    versions = []
    for number in random.sample(range(capacity), count):
        choices = []
        for size in reversed(section_sizes):
            number, index = divmod(number, size)
            choices.append(index)
        versions.append(choices[::-1])
    return versions
