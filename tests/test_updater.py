import hashlib
import io

import pytest

from dealhunter.services import updater


def release(tag="v0.2.0", assets=True):
    data = {"tag_name": tag, "body": "New things", "html_url": "https://github.com/o/r/releases/tag/" + tag,
            "assets": []}
    if assets:
        data["assets"] = [
            {"name": f"DealHunter-Setup-{tag.lstrip('v')}.exe", "browser_download_url": "https://x/setup.exe", "size": 5},
            {"name": "SHA256SUMS.txt", "browser_download_url": "https://x/sums.txt", "size": 1},
        ]
    return data


def test_version_compare():
    assert updater.is_newer("v0.2.0", "0.1.2")
    assert updater.is_newer("0.1.10", "0.1.9")
    assert updater.is_newer("1.0", "0.9.9")
    assert not updater.is_newer("0.1.2", "0.1.2")
    assert not updater.is_newer("v0.1.2", "0.1.2.0")
    assert not updater.is_newer("0.1.1", "0.1.2")


def test_newer_release_found():
    info = updater.check_for_update("0.1.2", "o/r", fetch=lambda url: release())
    assert info.version == "0.2.0" and info.installer_name == "DealHunter-Setup-0.2.0.exe"


def test_up_to_date():
    assert updater.check_for_update("0.2.0", "o/r", fetch=lambda url: release()) is None


def test_incomplete_release_is_not_used():
    with pytest.raises(updater.UpdateError):
        updater.check_for_update("0.1.2", "o/r", fetch=lambda url: release(assets=False))


def test_network_error_is_reported_not_crashing():
    def boom(url):
        raise OSError("no internet")
    with pytest.raises(updater.UpdateError):
        updater.check_for_update("0.1.2", "o/r", fetch=boom)


def test_checksum_parsing():
    text = "a" * 64 + "  DealHunter-Setup-0.2.0.exe\n" + "b" * 64 + " *other.txt\n"
    assert updater.expected_checksum(text, "DealHunter-Setup-0.2.0.exe") == "a" * 64
    with pytest.raises(updater.UpdateError):
        updater.expected_checksum(text, "missing.exe")


class FakeResponse(io.BytesIO):
    def __init__(self, data):
        super().__init__(data)
        self.headers = {"Content-Length": str(len(data))}

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


def fake_get(files):
    return lambda url, timeout=20.0: FakeResponse(files[url])


def info():
    return updater.UpdateInfo("0.2.0", "", "DealHunter-Setup-0.2.0.exe", "https://x/setup.exe", 0,
                              "https://x/sums.txt", "")


def test_download_verified(tmp_path, monkeypatch):
    payload = b"installer bytes"
    sums = f"{hashlib.sha256(payload).hexdigest()}  DealHunter-Setup-0.2.0.exe\n".encode()
    monkeypatch.setattr(updater, "_get", fake_get({"https://x/setup.exe": payload, "https://x/sums.txt": sums}))
    (tmp_path / "DealHunter-Setup-0.1.0.exe").write_bytes(b"old")
    path = updater.download_update(info(), folder=tmp_path)
    assert path.read_bytes() == payload
    assert not (tmp_path / "DealHunter-Setup-0.1.0.exe").exists()   # old download cleaned up


def test_damaged_download_is_deleted(tmp_path, monkeypatch):
    sums = ("0" * 64 + "  DealHunter-Setup-0.2.0.exe\n").encode()
    monkeypatch.setattr(updater, "_get", fake_get({"https://x/setup.exe": b"tampered", "https://x/sums.txt": sums}))
    with pytest.raises(updater.UpdateError):
        updater.download_update(info(), folder=tmp_path)
    assert list(tmp_path.iterdir()) == []


def test_not_installed_on_linux():
    assert updater.is_installed_app() is False
