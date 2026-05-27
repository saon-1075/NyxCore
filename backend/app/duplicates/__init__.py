"""Duplicate-file detection subpackage."""

from app.duplicates.detector import DuplicateGroup, find_duplicates, hash_file

__all__ = ["DuplicateGroup", "find_duplicates", "hash_file"]
