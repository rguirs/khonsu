"""Category bases. Each is a 3-line subclass of Component that only fixes `category`.
Nothing elsewhere enumerates them, so a new category never edits existing files."""
from .generator import Generator
from .method import Method
from .reader import Reader
from .writer import Writer
