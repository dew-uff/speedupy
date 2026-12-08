"""Classes in the arguments: one passed directly, one held by an object (#185)."""

import fractions

from speedupy.speedupy import deterministic


class Polygon:
    def __init__(self, sides):
        self._sides = sides

    @property
    def sides(self):
        return self._sides


class Registry:
    def __init__(self, kind):
        self._kinds = {"default": kind}


@deterministic
def build(kind, n):
    return [kind(i).sides for i in range(n)]


@deterministic
def describe(registry, values):
    return f"{registry._kinds['default'].__name__}: {sum(values)}"


@deterministic
def convert(kind, value):
    return str(kind(value))


def main():
    print(build(Polygon, 4))
    print(describe(Registry(Polygon), [1, 2, 3]))
    print(convert(fractions.Fraction, "3/4"))
    print(convert(float, "0.5"))


if __name__ == "__main__":
    main()
