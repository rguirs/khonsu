from khonsu.core.component import Component


class Reader(Component):
    """Category base for 'reader' components. One file per category: a new category is a new file."""

    category = "reader"
