"""Check GitHub's stable release metadata before changing the Homebrew formula."""
import hashlib
import json
from pathlib import Path
import re
import sys

REPO = "https://github.com/flora535/kdbx-ai"
VERSION = r"(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)"


def require(ok, reason="malformed formula"):
    if not ok:
        raise ValueError(reason)


def url(version):
    return f"{REPO}/releases/download/v{version}/kdbx-ai-{version}-macos-arm64.tar.gz"


def release_info(data):
    require(isinstance(data, dict) and data.get("draft") is False and data.get("prerelease") is False,
            "stable releases only")
    tag = data["tag_name"]
    require(re.fullmatch("v" + VERSION, tag) and data["html_url"] == f"{REPO}/releases/tag/{tag}", "invalid tag")
    version = tag[1:]
    matches = [a for a in data["assets"] if a["name"] == f"kdbx-ai-{version}-macos-arm64.tar.gz"]
    require(len(matches) == 1 and matches[0]["browser_download_url"] == url(version), "unexpected asset")
    digest = matches[0]["digest"]
    require(re.fullmatch(r"sha256:[0-9a-f]{64}", digest), "invalid release digest")
    return version, digest[7:]


def update(text, version, digest):
    require(text.startswith("class KdbxAi < Formula\n") and text.rstrip().endswith("\nend"))
    versions = re.findall(r'^  version "(' + VERSION + r')"$', text, re.M)
    hashes = re.findall(r'^  sha256 "([0-9a-f]{64})"$', text, re.M)
    require(len(versions) == len(hashes) == 1)
    old = versions[0]
    for field in ("url", "version", "sha256"):
        require(len(re.findall(r"^\s*" + field + r"\s", text, re.M)) == 1)
    lines = text.splitlines(keepends=True)
    replacements = {f'  url "{url(old)}"': f'  url "{url(version)}"',
                    f'  version "{old}"': f'  version "{version}"',
                    f'  sha256 "{hashes[0]}"': f'  sha256 "{digest}"'}
    for binary in ("kda", "kdbx-ai"):
        check = f'    assert_match "kda {old}", shell_output("#{{bin}}/{binary} --version")'
        replacements[check] = check.replace(old, version)
    for line in replacements:
        require(lines.count(line + "\n") == 1)
    require(tuple(map(int, version.split("."))) >= tuple(map(int, old.split("."))), "refusing downgrade")
    require(old != version or digest == hashes[0], "refusing to change sha256 of an existing version")
    return "".join(replacements.get(line.rstrip("\n"), line.rstrip("\n")) + ("\n" if line.endswith("\n") else "")
                   for line in lines)


def main(metadata, archive, formula):
    version, digest = release_info(json.loads(metadata.read_bytes()))
    with archive.open("rb") as source:
        require(hashlib.file_digest(source, "sha256").hexdigest() == digest, "archive digest does not match")
    original = formula.read_text()
    result = update(original, version, digest)
    if result == original:
        print("Formula already at", version)
        return
    temporary = formula.with_suffix(".new")
    temporary.write_text(result)
    temporary.replace(formula)
    print("Verified formula update to", version)


if __name__ == "__main__":
    if len(sys.argv) != 4:
        print("usage: update_formula.py RELEASE ARCHIVE FORMULA", file=sys.stderr)
        sys.exit(2)
    try:
        main(*map(Path, sys.argv[1:]))
    except (KeyError, TypeError, ValueError, OSError) as error:
        sys.exit(str(error))
