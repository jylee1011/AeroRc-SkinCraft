"""Publish only a verified pair. Public releases are never modified."""
import json
import os
from pathlib import Path
from urllib.request import Request, urlopen

from release import filenames, require, sha, verify, version


class GitHub:
    def __init__(self, repo):
        self.repo = repo
        self.api = "https://api.github.com/repos/" + repo

    def call(self, path, method="GET", data=None, media="application/json"):
        url = self.api + path
        if path.startswith("/uploads/"):
            url = "https://uploads.github.com/repos/" + self.repo + path[len("/uploads"):]
        headers = {"Accept": "application/vnd.github+json", "Content-Type": media,
                   "Authorization": "Bearer " + os.environ["GH_TOKEN"]}
        if isinstance(data, dict):
            data = json.dumps(data).encode()
        with urlopen(Request(url, data=data, method=method, headers=headers), timeout=90) as resp:
            return json.load(resp)

    def releases(self):
        page = 1
        while True:
            rows = self.call(f"/releases?per_page=100&page={page}")
            yield from rows
            if len(rows) < 100:
                return
            page += 1


def publish(api, tag, commit, folder, dry_run=False):
    digest = verify(tag, folder, smoke=False)
    assets = {name: (folder / name).read_bytes() for name in filenames(tag)}
    hashes = {k: "sha256:" + sha(v) for k, v in assets.items()}
    preview = "-" in tag
    title = "AeroRc-SkinCraft " + tag
    marker = f"<!-- skincraft:{commit}:{digest} -->"
    body = (f"Assets에서 `{filenames(tag)[0]}`과 같은 이름의 `.sha256` 파일을 받으세요. "
            "압축을 풀고 README.md의 안내를 따라 실행하세요.\n\n"
            f"SHA-256 `{digest}`\n\n"
            f"[설계 기준과 입력 자료](https://github.com/{api.repo}/blob/{commit}/SKIN-DESIGN.md)\n\n"
            "자동 검증 범위는 ZIP 무결성, 버전, 예제 입력과 폐쇄 계획입니다. "
            "Fusion 실기 검증은 포함하지 않습니다.\n\n" + marker)
    if dry_run:
        print("Dry run only:", title, "prerelease" if preview else "stable", hashes)
        return

    def check_ref():
        current = api.call("/commits/refs/tags/" + tag)
        require(current["sha"] == commit, "Tag changed during build")

    def validate_assets(release, complete):
        seen = set()
        for entry in release["assets"]:
            key = entry["name"]
            require(key in hashes and key not in seen and entry["state"] == "uploaded"
                    and entry["digest"] == hashes[key] and entry["size"] == len(assets[key]),
                    f"Unexpected or damaged release asset: {key}")
            seen.add(key)
        if complete:
            require(seen == set(assets), "Incomplete GitHub assets")
        return seen

    check_ref()
    releases = list(api.releases())
    matching = [r for r in releases if r["tag_name"] == tag]
    require(len(matching) <= 1, "Multiple releases for this tag")
    if matching:
        item = matching[0]
        require(marker in (item.get("body") or ""), "Refusing to modify an unrelated release")
        if not item["draft"]:
            validate_assets(item, True)
            print("Already published:", item["html_url"])
            return
    else:
        item = api.call("/releases", "POST", dict(tag_name=tag, target_commitish=commit,
                        name=title, draft=True, prerelease=preview, body=body))
    require(item["draft"] and item["tag_name"] == tag, "Expected matching draft")
    path = "/releases/" + str(item["id"])
    seen = validate_assets(item, False)
    for name, content in assets.items():
        if name not in seen:
            api.call("/uploads" + path + "/assets?name=" + name, "POST", content,
                     "application/zip" if name.endswith(".zip") else "text/plain")
    draft = api.call(path)
    require(draft["draft"] and draft["tag_name"] == tag and marker in draft["body"], "Draft changed")
    validate_assets(draft, True)
    check_ref()
    # Do not promote a prerelease or an older maintenance release over a newer stable.
    def number(value):
        return tuple(map(int, version(value).split(".")))
    promote = not preview and not any(
        not r["draft"] and not r["prerelease"] and stable(r["tag_name"])
        and number(r["tag_name"]) > number(tag) for r in releases)
    result = api.call(path, "PATCH", dict(draft=False, prerelease=preview,
                                        make_latest="true" if promote else "false"))
    require(not result["draft"] and result["prerelease"] == preview, "Publication failed")
    validate_assets(result, True)
    print(result["html_url"])


def stable(tag):
    from release import TAG
    return TAG.fullmatch(tag) and "-" not in tag


if __name__ == "__main__":
    publish(GitHub(os.environ["GITHUB_REPOSITORY"]), os.environ["RELEASE_TAG"],
            os.environ["GITHUB_SHA"], Path("out"), dry_run=os.environ["GITHUB_EVENT_NAME"] != "push")
