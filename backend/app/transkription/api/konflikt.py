class Konflikt(Exception):
    """Der Stand ist veraltet: neu lesen, dann ändern."""

    def __str__(self) -> str:
        return super().__str__() or "Inzwischen geändert: bitte neu laden und dann ändern"
