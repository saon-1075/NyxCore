"""
Lookup tables for rule-based classification.

Centralised so rules don't sprinkle their own ad-hoc lists. Tweak here to
adjust classifier behaviour for a deployment without touching rule code.

Matching rules
--------------
* Extensions are stored lowercased *with* the leading dot.
* Path-component sets are stored lowercased; rules lower the haystack.
* Path-prefix tuples are stored lowercased and use forward slashes; rules
  normalise the input the same way before ``startswith``.
"""
from __future__ import annotations

# ---------------------------------------------------------------------------
# Directory-name fragments — matched against individual path components
# ---------------------------------------------------------------------------

#: Path components that strongly suggest temp/cache content. These are
#: distinctive enough that a positive match is high-confidence on its own.
TEMP_DIR_NAMES = frozenset({
    "temp", "tmp",
    "cache", "caches",
    "logs", "log",
    "crash dumps", "crashdumps",
    "thumbnails",
    "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache", ".tox",
    "node_modules", ".gradle",
    ".cache",
})

#: *High-confidence* system-path components — names that are essentially
#: never used outside system contexts. Generic words like "system",
#: "library", "var", "lib", "usr" are deliberately *excluded* here because
#: users routinely use them as folder names (e.g. ``~/Music/library``).
#: System detection by generic word is what produces silent false-positive
#: SYSTEM classifications; absolute-path prefixes catch those cases instead.
DISTINCTIVE_SYSTEM_DIR_NAMES = frozenset({
    "system32", "syswow64", "winsxs", "drivers",
    "frameworks",   # macOS /System/Library/Frameworks
    "kernel",
})

#: Path components where executables are commonly downloaded but unvetted.
UNSAFE_EXECUTABLE_PATH_HINTS = frozenset({
    "downloads", "download",
    "desktop",
    "tmp", "temp",
    "attachments", "mail attachments",
})

#: Path components that strongly suggest legitimate user content. Kept
#: distinctive enough that false positives are rare.
USER_CONTENT_PATH_HINTS = frozenset({
    "documents", "document",
    "pictures", "photos",
    "music", "audio",
    "videos", "video", "movies", "movie",
})

# ---------------------------------------------------------------------------
# Absolute path prefixes — matched with ``normalised.startswith(prefix)``
# where ``normalised`` is lowercase and uses forward slashes.
# ---------------------------------------------------------------------------

#: Normalised absolute prefixes for system roots, per OS. We only target
#: the default system drive on Windows (C:); a non-default-drive Windows
#: install will miss these and fall back to ``DISTINCTIVE_SYSTEM_DIR_NAMES``.
SYSTEM_PATH_PREFIXES: tuple[str, ...] = (
    # Windows
    "c:/windows/",
    "c:/program files/",
    "c:/program files (x86)/",
    "c:/programdata/",
    # macOS
    "/system/",
    "/library/",
    "/private/var/",
    "/private/etc/",
    "/applications/",
    # Linux
    "/proc/", "/sys/", "/dev/",
    "/boot/",
    "/etc/",
    "/usr/", "/var/", "/opt/",
    "/lib/", "/lib64/",
    "/sbin/", "/bin/",
)

# ---------------------------------------------------------------------------
# Extension sets
# ---------------------------------------------------------------------------

TEMP_EXTENSIONS = frozenset({
    ".tmp", ".temp", ".cache", ".log", ".bak", ".old",
    ".swp", ".swo", ".swn",
    ".crdownload", ".part", ".partial", ".download",
    ".dmp",
    ".~tmp", ".~lock",
})

#: Compiled / intermediate code artefacts: cleanup candidates.
BUILD_ARTIFACT_EXTENSIONS = frozenset({
    ".pyc", ".pyo",
    ".class",
    ".o", ".obj", ".lib", ".a",
    ".d",
})

EXECUTABLE_EXTENSIONS = frozenset({
    # Windows
    ".exe", ".msi", ".bat", ".cmd", ".com", ".pif", ".scr",
    ".vbs", ".vbe", ".jse", ".ws", ".wsf", ".wsh",
    ".ps1", ".psm1",
    # Unix
    ".sh", ".bash", ".zsh", ".fish", ".csh", ".ksh",
    # macOS
    ".app", ".dmg", ".pkg",
    # Linux packages
    ".deb", ".rpm", ".appimage",
    # Cross-platform installers
    ".jar",
})

#: Subset of executables most often used in phishing — used for stronger weights.
DANGEROUS_EXECUTABLE_EXTENSIONS = frozenset({
    ".exe", ".scr", ".bat", ".cmd", ".com", ".pif",
    ".vbs", ".vbe", ".jse", ".wsf", ".ps1",
    ".msi",
})

DOCUMENT_EXTENSIONS = frozenset({
    ".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx",
    ".txt", ".md", ".rst", ".rtf",
    ".odt", ".ods", ".odp",
    ".epub", ".mobi",
    ".csv", ".tsv",
    ".json", ".yaml", ".yml", ".toml", ".xml",
})

MEDIA_EXTENSIONS = frozenset({
    # Images
    ".jpg", ".jpeg", ".png", ".gif", ".bmp", ".tiff",
    ".heic", ".webp", ".svg", ".raw", ".cr2", ".nef", ".arw",
    # Video
    ".mp4", ".mov", ".avi", ".mkv", ".webm", ".flv", ".wmv", ".m4v",
    # Audio
    ".mp3", ".wav", ".flac", ".ogg", ".m4a", ".aac", ".wma",
})

CODE_EXTENSIONS = frozenset({
    ".py", ".pyx", ".pyi",
    ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs",
    ".java", ".kt", ".kts", ".scala", ".groovy",
    ".c", ".cpp", ".cc", ".cxx", ".h", ".hpp",
    ".cs", ".vb", ".fs",
    ".go", ".rs", ".rb", ".php", ".pl", ".lua",
    ".swift", ".m", ".mm",
    ".html", ".css", ".scss", ".sass", ".less",
    ".vue", ".svelte",
    ".sql", ".graphql", ".proto",
})

SYSTEM_EXTENSIONS = frozenset({
    ".sys", ".dll", ".drv", ".ocx", ".efi",
    ".so", ".dylib",
})

#: Extensions a phishing payload most commonly *masquerades as*. Anything in
#: this set, when seen as the inner extension before a dangerous executable
#: extension, fires the double-extension rule.
MASQUERADE_EXTENSIONS = (
    DOCUMENT_EXTENSIONS | MEDIA_EXTENSIONS | CODE_EXTENSIONS
)

#: Pre-computed union of every catalogued extension. Built once at module
#: load — the unknown-extension rule consulted this on every evaluation in
#: the previous design and that was 12M frozenset unions per million-file
#: scan for no reason.
KNOWN_EXTENSIONS: frozenset[str] = (
    TEMP_EXTENSIONS
    | BUILD_ARTIFACT_EXTENSIONS
    | EXECUTABLE_EXTENSIONS
    | DOCUMENT_EXTENSIONS
    | MEDIA_EXTENSIONS
    | CODE_EXTENSIONS
    | SYSTEM_EXTENSIONS
)
