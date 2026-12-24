# How a new version is published (for the developer)

1. Make and test the changes (`python -m pytest tests`).
2. Raise `APP_VERSION` in `dealhunter/__init__.py` (for example 0.1.2 -> 0.1.3).
3. Add a `## 0.1.3` section at the top of `CHANGELOG.md` (shown to users as "What's new").
4. Commit and push to `main`.
5. Publish: push `main` to the `release` branch (`git push origin main:release`).
   GitHub Actions ("Build and publish release") then tests the code, builds
   `DealHunter-Setup-0.1.3.exe` + `SHA256SUMS.txt` and publishes release `v0.1.3`
   (about 5 minutes). It stops if that version was already released.
   (Publishing a release on the GitHub website with tag `v0.1.3` still works too.)
6. Installed copies find it within 24 hours (or at next start), download it, verify the
   checksum, and update.

Never re-use or delete a published version number; always release a higher one.
