from dataclasses import fields


class Entity:
    """Mixin for dataclasses that mirror a table row. `from_row` copies the columns a row has (overrides win) and turns BOOLS to bool."""
    BOOLS: tuple = ()

    @classmethod
    def from_row(cls, row, **overrides):
        keys = row.keys()
        d = {f.name: row[f.name] for f in fields(cls) if f.name in keys}
        d.update(overrides)
        for b in cls.BOOLS:
            if b in d: d[b] = bool(d[b])
        return cls(**d)
