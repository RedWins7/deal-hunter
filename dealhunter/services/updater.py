"""
Automatic updates from GitHub Releases.

How it works:
1. Ask GitHub for the newest release of the Deal Hunter project
   (https://api.github.com/repos/<owner>/<repo>/releases/latest).
2. If its version is newer than this app, download the installer
   (DealHunter-Setup-<version>.exe) and the checksum file SHA256SUMS.txt.
3. Check the installer's SHA-256 checksum, so a broken or altered download
   is never run.
4. Run the installer silently (/S). With /RELAUNCH it starts Deal Hunter
   again when it's done. Your data is stored elsewhere and is never touched.

This file has no screens, so it can be tested on its own.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import subprocess
import sys
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .. import APP_VERSION, UPDATE_REPO, paths

log = logging.getLogger(__name__)
USER_AGENT = "DealHunter-Updater"
INSTALLER_PATTERN = re.compile(r"^DealHunter-Setup-(\d+(?:\.\d+)*)\.exe$")


class UpdateError(Exception):
    pass


@dataclass
class UpdateInfo:
    version: str
    notes: str
    installer_name: str
    installer_url: str
    installer_size: int
    checksums_url: str
    page_url: str


def parse_version(text: str) -> tuple[int, ...]:
    """'0.1.2 (Phase 1)' -> (0, 1, 2);  'v1.10' -> (1, 10)"""
    match = re.search(r"(\d+(?:\.\d+)*)", text or "")
    if not match:
        return (0,)
    return tuple(int(p) for p in match.group(1).split("."))


def is_newer(candidate: str, current: str) -> bool:
    a, b = parse_version(candidate), parse_version(current)
    length = max(len(a), len(b))
    return a + (0,) * (length - len(a)) > b + (0,) * (length - len(b))


def is_installed_app() -> bool:
    """True when running from the Windows installer's folder (updates only make sense there)."""
    install_dir = paths.PROJECT_ROOT.parent
    return (sys.platform == "win32" and (install_dir / "Deal Hunter.exe").exists()
            and (install_dir / "Uninstall.exe").exists())


def updates_configured() -> bool:
    return bool(UPDATE_REPO) and "/" in UPDATE_REPO


def _get(url: str, timeout: float = 20.0):
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT,
                                                   "Accept": "application/vnd.github+json"})
    return urllib.request.urlopen(request, timeout=timeout)


def check_for_update(current_version: str = APP_VERSION, repo: str = UPDATE_REPO,
                     fetch: Callable[[str], dict] | None = None) -> UpdateInfo | None:
    """Return information about a newer release, or None if this app is up to date."""
    if not repo:
        raise UpdateError("No update location is set.")
    url = f"https://api.github.com/repos/{repo}/releases/latest"
    try:
        if fetch:
            release = fetch(url)
        else:
            with _get(url) as response:
                release = json.loads(response.read().decode("utf-8"))
    except UpdateError:
        raise
    except Exception as exc:
        raise UpdateError(f"Could not check for updates: {exc}") from exc

    version = release.get("tag_name", "")
    if not is_newer(version, current_version):
        return None
    installer = checksums = None
    for asset in release.get("assets", []):
        name = asset.get("name", "")
        if INSTALLER_PATTERN.match(name):
            installer = asset
        elif name == "SHA256SUMS.txt":
            checksums = asset
    if not installer or not checksums:
        raise UpdateError(f"Version {version} is not complete yet (installer or checksum missing).")
    return UpdateInfo(
        version=version.lstrip("v"), notes=release.get("body") or "",
        installer_name=installer["name"], installer_url=installer["browser_download_url"],
        installer_size=int(installer.get("size") or 0),
        checksums_url=checksums["browser_download_url"],
        page_url=release.get("html_url", ""))


def expected_checksum(checksums_text: str, filename: str) -> str:
    """Find a file's SHA-256 in a 'sha256sum' style file: '<hex>  <name>' per line."""
    for line in checksums_text.splitlines():
        parts = line.strip().split()
        if len(parts) >= 2 and parts[-1].lstrip("*") == filename and re.fullmatch(r"[0-9a-fA-F]{64}", parts[0]):
            return parts[0].lower()
    raise UpdateError(f"No checksum listed for {filename}.")


def download_update(info: UpdateInfo, progress: Callable[[int, int], None] | None = None,
                    folder: Path | None = None) -> Path:
    """Download and verify the installer. Returns its path (only if the checksum matches)."""
    folder = folder or (paths.DATA_DIR / "updates")
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / info.installer_name
    partial = target.with_suffix(".part")
    try:
        with _get(info.checksums_url) as response:
            expected = expected_checksum(response.read().decode("utf-8"), info.installer_name)
        digest = hashlib.sha256()
        done = 0
        with _get(info.installer_url, timeout=60) as response, open(partial, "wb") as out:
            total = int(response.headers.get("Content-Length") or info.installer_size or 0)
            while True:
                chunk = response.read(256 * 1024)
                if not chunk:
                    break
                out.write(chunk)
                digest.update(chunk)
                done += len(chunk)
                if progress:
                    progress(done, total)
    except UpdateError:
        partial.unlink(missing_ok=True)
        raise
    except Exception as exc:
        partial.unlink(missing_ok=True)
        raise UpdateError(f"Download failed: {exc}") from exc

    if digest.hexdigest() != expected:
        partial.unlink(missing_ok=True)
        raise UpdateError("The downloaded update was damaged (checksum mismatch), so it was deleted. "
                          "It will be tried again later.")
    partial.replace(target)
    # Remove older downloaded installers
    for old in folder.glob("DealHunter-Setup-*.exe"):
        if old != target:
            old.unlink(missing_ok=True)
    return target


def start_installer(installer: Path, relaunch: bool) -> None:
    """Start the installer silently in the background. The app should quit right after."""
    args = [str(installer), "/S"]
    if relaunch:
        args.append("/RELAUNCH")
    flags = 0
    if sys.platform == "win32":
        flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    log.info("Starting installer %s (relaunch=%s)", installer, relaunch)
    subprocess.Popen(args, creationflags=flags, close_fds=True)
