import pytest

from media_server.media_kinds import extension_of, kind_of


@pytest.mark.parametrize(
    ("filename", "extension", "kind"),
    [
        ("a.JPG", ".jpg", "image"),
        ("b.jpg", ".jpg", "image"),
        ("clip.MoV", ".mov", "video"),
        ("voice.m4a", ".m4a", "audio"),
        ("README", "", "other"),
        (".DS_Store", "", "other"),
        ("archive.tar.gz", ".gz", "other"),
        ("notes.txt", ".txt", "other"),
        ("photo.jpg.json", ".json", "other"),
    ],
)
def test_classification_by_case_insensitive_last_extension(filename: str, extension: str, kind: str) -> None:
    assert extension_of(filename) == extension
    assert kind_of(extension) == kind
