"""Every text file in the working tree has LF line endings, as `.gitattributes` says.

Git turns CRLF into LF when it adds a file, so no commit carries it, but an edit on Windows can still write CRLF into
the working tree (M-356 and the entries before it). This catches it when the tests run locally; continuous integration's
checkout is always LF.
"""

import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]


def working_tree_endings() -> dict[str, str]:
    """Each tracked or new, not ignored, file's line endings in the working tree, as `git ls-files --eol` gives them."""
    endings: dict[str, str] = {}
    for listing in (["--cached"], ["--others", "--exclude-standard"]):
        result = subprocess.run(
            ["git", "ls-files", "--eol", "-z", *listing], cwd=REPO_ROOT, capture_output=True, check=True
        )
        for entry in result.stdout.decode("utf-8").split("\0"):
            if entry:
                info, path = entry.split("\t", 1)
                endings[path] = info.split()[1]  # "i/lf w/crlf attr/...": the second field is the working tree's
    return endings


def test_no_text_file_in_the_working_tree_has_crlf_line_endings() -> None:
    """Also none mixes the two."""
    endings = working_tree_endings()

    assert endings  # the listing read the repository
    assert sorted(path for path, ending in endings.items() if ending in {"w/crlf", "w/mixed"}) == []
