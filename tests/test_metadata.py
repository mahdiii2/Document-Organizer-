import hashlib

from organizer_v2.core.metadata import file_hash, get_file_metadata


def test_file_hash_and_metadata(tmp_path):
    path = tmp_path / "Example.PDF"
    content = b"document organizer test"
    path.write_bytes(content)

    metadata = get_file_metadata(str(path))

    assert file_hash(str(path)) == hashlib.sha256(content).hexdigest()
    assert metadata["file_hash"] == hashlib.sha256(content).hexdigest()
    assert metadata["file_name"] == "Example.PDF"
    assert metadata["file_extension"] == ".pdf"
    assert metadata["mime_type"] == "application/pdf"
    assert metadata["size_kb"] > 0
