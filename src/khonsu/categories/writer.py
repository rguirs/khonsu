from khonsu.core.component import Component


class Writer(Component):
    """Category base for 'writer' components. One file per category: a new category is a new file."""

    category = "writer"
