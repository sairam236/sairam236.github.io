#!/usr/bin/env python3
"""把 debs/ 打包成一个 Sileo（APT）源，输出到 _site/。

为什么不用 `apt-ftparchive release .` 一把梭：
它会把 Release 自己也写进校验和列表 —— 自引用。客户端验证 Release 时，
校验和要么对不上（文件正在写），要么指向一个已被替换的文件。Debian 官方
的 Release 不包含自己，这里照着来。

    python3 tools/build_repo.py --base-url https://sidevoicerepo.github.io

产物（_site/）：
    Packages / Packages.gz / .bz2 / .xz
    Release  (+ Release.gpg / InRelease 如果有签名密钥)
    CydiaIcon.png / sileo-featured.json / depictions/ / debs/ / index.html
"""
from __future__ import annotations

import argparse
import bz2
import gzip
import hashlib
import lzma
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "_site"

# Packages 里我们希望出现的字段顺序（不在这里的字段排在后面，保持原样）
FIELD_ORDER = [
    "Package", "Name", "Version", "Architecture", "Description",
    "Maintainer", "Author", "Section", "Depends", "Pre-Depends",
    "Installed-Size", "Filename", "Size", "MD5sum", "SHA1", "SHA256",
    "SHA512", "Icon", "Depiction", "SileoDepiction",
    "Homepage", "Tag", "Priority", "Conflicts", "Replaces", "Provides",
]

DEFAULT_CONFIG = {
    "repo": {
        "origin": "SideVoice Repo",
        "label": "SideVoice",
        "suite": "stable",
        "version": "1.0",
        "codename": "ios",
        "architectures": "iphoneos-arm64 iphoneos-arm",
        "components": "main",
        "description": "SideVoice 个人 iOS 越狱插件发布源（支持无根与有根越狱）",
    },
    # 首页精选横幅；图片放 featured/ 下。留空就不生成 sileo-featured.json
    "featured": [],
    "icons": {},
}


# ---------------------------------------------------------------- 工具函数

def run(args: list[str], **kw) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(args, check=True, capture_output=True, text=True, **kw)
    except FileNotFoundError:
        sys.exit(f"找不到 {args[0]}，先装：sudo apt install apt-utils binutils")
    except subprocess.CalledProcessError as e:
        sys.exit(f"{' '.join(args)} 失败：\n{e.stderr.strip()}")


def load_config() -> dict:
    path = ROOT / "config.json"
    cfg = json.loads(json.dumps(DEFAULT_CONFIG))  # deep copy
    if path.is_file():
        try:
            user = json.loads(path.read_text("utf-8"))
        except json.JSONDecodeError as e:
            sys.exit(f"config.json 不是合法 JSON：{e}")
        cfg["repo"].update(user.get("repo", {}))
        cfg["featured"] = user.get("featured", [])
        cfg["icons"] = user.get("icons", {})
    return cfg


def sha(path: Path, algo: str) -> str:
    h = hashlib.new(algo)
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def reorder(stanza: str) -> str:
    """按 FIELD_ORDER 重排字段；多行字段（如 Description）的续行跟着走。"""
    lines = stanza.splitlines()
    fields: list[tuple[str, list[str]]] = []
    for line in lines:
        if line.startswith((" ", "\t")) and fields:
            fields[-1][1].append(line)          # 续行
        elif ":" in line:
            key = line.split(":", 1)[0]
            fields.append((key, [line]))
        elif line.strip() and fields:
            fields[-1][1].append(line)
    rank = {k: i for i, k in enumerate(FIELD_ORDER)}
    fields.sort(key=lambda kv: rank.get(kv[0], len(FIELD_ORDER)))
    return "\n".join(l for _, block in fields for l in block)


# ---------------------------------------------------------------- 索引生成

def parse_debs() -> list[dict]:
    """用 apt-ftparchive 读 deb 元信息（它比手写 dctrl 解析稳）。"""
    debdir = ROOT / "debs"
    debs = sorted(debdir.glob("*.deb")) if debdir.is_dir() else []
    if not debs:
        return []

    # apt-ftparchive 要在 debs/ 的父目录里跑，Filename 才会是 debs/xxx.deb
    out = run(["apt-ftparchive", "packages", "debs"], cwd=ROOT).stdout
    entries = []
    for stanza in out.strip().split("\n\n"):
        if not stanza.strip():
            continue
        d: dict[str, str] = {}
        last = None
        for line in stanza.splitlines():
            if line.startswith((" ", "\t")) and last:
                d[last] += "\n" + line
            elif ":" in line:
                k, v = line.split(":", 1)
                last = k.strip()
                d[last] = v.strip()
        entries.append(d)

    # apt-ftparchive 的 Filename 已经是相对路径 debs/xxx.deb，不用改；
    # 但 Architecture 要与 Release 一致，否则客户端会过滤掉这个包。
    names = {e.get("Package") for e in entries}
    missing = names - {e["Package"] for e in entries if e.get("Architecture")}
    if missing:
        print(f"  警告：这些包没有 Architecture 字段，客户端可能不显示：{sorted(missing)}")
    return entries


def decorate(entries: list[dict], cfg: dict, base: str) -> list[dict]:
    """补上 Sileo 需要的 Icon / Depiction / SileoDepiction。"""
    base = base.rstrip("/")
    for e in entries:
        pkg = e["Package"]
        slug = pkg.split(".")[-1]

        # depiction：depictions/<bundle id>.json 或 depictions/<slug>.json
        for cand in (ROOT / "depictions" / f"{pkg}.json", ROOT / "depictions" / f"{slug}.json"):
            if cand.is_file():
                e["SileoDepiction"] = f"{base}/depictions/{cand.name}"
                break

        # icon：config.json 的 icons 映射优先，其次 icons/<slug>.png
        icon = cfg["icons"].get(pkg)
        if icon:
            e["Icon"] = icon if icon.startswith("http") else f"{base}/{icon.lstrip('/')}"
        elif (ROOT / "icons" / f"{slug}.png").is_file():
            e["Icon"] = f"{base}/icons/{slug}.png"

    return entries


def write_packages(entries: list[dict]) -> list[Path]:
    text = "\n\n".join(reorder(_serialize(e)) for e in entries)
    text = text.rstrip("\n") + "\n" if text else ""

    written = []
    raw = SITE / "Packages"
    raw.write_text(text, "utf-8")
    written.append(raw)

    data = text.encode()
    # mtime=0：同样的内容每次产出同样字节，方便 CI 判断是否真的有变化
    gz = SITE / "Packages.gz"
    with gzip.GzipFile(gz, "wb", mtime=0) as f:
        f.write(data)
    written.append(gz)

    bz = SITE / "Packages.bz2"
    bz.write_bytes(bz2.compress(data))
    written.append(bz)

    xz = SITE / "Packages.xz"
    xz.write_bytes(lzma.compress(data))
    written.append(xz)

    return written


def _serialize(e: dict) -> str:
    return "\n".join(f"{k}: {v}" for k, v in e.items() if v)


def write_release(cfg: dict, files: list[Path]) -> Path:
    rel = cfg["repo"]
    lines = [
        f"Origin: {rel['origin']}",
        f"Label: {rel['label']}",
        f"Suite: {rel['suite']}",
        f"Version: {rel['version']}",
        f"Codename: {rel['codename']}",
        f"Architectures: {rel['architectures']}",
        f"Components: {rel['components']}",
        f"Description: {rel['description']}",
        # Date 用 UTC，客户端不看，但 Debian 格式要求有
        "Date: " + _now_rfc2822(),
    ]
    # 作者与联系方式：Debian 规范没有这两个字段，但写在 Description 之后
    # 不影响任何客户端解析，apt 会原样保留。有些客户端还会显示 Origin 之外的署名。
    if rel.get("author"):
        lines.insert(8, f"Author: {rel['author']}")
    if rel.get("contact"):
        lines.insert(9, f"Contact: {rel['contact']}")

    # 只写真实的文件，绝不包含 Release 自己
    for algo, label in (("md5", "MD5Sum"), ("sha1", "SHA1"), ("sha256", "SHA256"), ("sha512", "SHA512")):
        lines.append(f"{label}:")
        for f in files:
            name = f.relative_to(SITE).as_posix()
            lines.append(f" {sha(f, algo)} {f.stat().st_size:>16} {name}")

    path = SITE / "Release"
    path.write_text("\n".join(lines) + "\n", "utf-8")
    return path


def _now_rfc2822() -> str:
    import datetime
    d = datetime.datetime.now(datetime.timezone.utc)
    return d.strftime("%a, %d %b %Y %H:%M:%S +0000")


def sign(cfg: dict, files: list[Path]) -> None:
    """有 GPG 密钥就签名。没有就跳过——未签名源照样能用，只是客户端会提示。"""
    key = os.environ.get("GPG_KEY_ID", "").strip()
    if not key:
        # 没显式指定就试一下本机有没有可用私钥
        try:
            out = subprocess.run(["gpg", "--list-secret-keys", "--with-colons"],
                                 capture_output=True, text=True, timeout=10)
            for line in out.stdout.splitlines():
                if line.startswith("fpr:"):
                    key = line.split(":")[9]
                    break
        except (FileNotFoundError, subprocess.TimeoutExpired):
            pass
    if not key:
        print("  签名：跳过（没有找到私钥）")
        return

    release = SITE / "Release"
    gpg = ["gpg", "--batch", "--yes", "--armor"]
    passphrase = os.environ.get("GPG_PASSPHRASE", "")
    if passphrase:
        gpg += ["--pinentry-mode", "loopback", "--passphrase", passphrase]

    # Release.gpg：分离签名
    detached = subprocess.run(gpg + ["--detach-sign", "--output", str(SITE / "Release.gpg"), str(release)],
                              capture_output=True, text=True)
    if detached.returncode != 0:
        print(f"  签名：失败 —— {detached.stderr.strip()}")
        return

    # InRelease：内联签名（现代客户端优先用它）
    inline = subprocess.run(gpg + ["--clearsign", "--output", str(SITE / "InRelease"), str(release)],
                            capture_output=True, text=True)
    if inline.returncode != 0:
        (SITE / "Release.gpg").unlink(missing_ok=True)
        print(f"  签名：失败 —— {inline.stderr.strip()}")
        return

    files.extend([SITE / "Release.gpg", SITE / "InRelease"])

    # 公钥也给用户一份，便于手动导入 / apt 交叉验证
    for name, extra in (("repo.gpg", []), ("repo.asc", ["--armor"])):
        pub = subprocess.run(["gpg", "--export"] + extra + [key], capture_output=True)
        if pub.stdout:
            (SITE / name).write_bytes(pub.stdout)

    print(f"  签名：Release.gpg + InRelease（key {key[:16]}…）")


def write_featured(cfg: dict, base: str, entries: list[dict]) -> None:
    banners = cfg.get("featured") or []
    if not banners:
        print("  精选横幅：跳过（config.json 的 featured 是空的）")
        return

    base = base.rstrip("/")
    known = {e.get("Package") for e in entries}
    items = []
    for b in banners:
        img = b.get("image", "")
        src = ROOT / "featured" / Path(img).name if img else None
        if not src or not src.is_file():
            print(f"  精选横幅：跳过 {b.get('title', '?')}（找不到图 {img}）")
            continue
        pkg = b.get("package", "")
        # 横幅指向一个还不存在的包，Sileo 里就是一张点不动的图。
        # 等包进了 debs/ 再自动出现，比留一张死图好。
        if pkg and pkg not in known:
            print(f"  精选横幅：跳过 {b.get('title', '?')}（包 {pkg} 还不在索引里）")
            continue
        items.append({
            "url": f"{base}/featured/{src.name}",
            "title": b.get("title", ""),
            "package": pkg,
            "hideShadow": b.get("hideShadow", True),
        })

    if not items:
        return

    payload = {
        "class": "FeaturedBannersView",
        "itemSize": "{263, 148}",
        "itemCornerRadius": 10,
        "banners": items,
    }
    (SITE / "sileo-featured.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", "utf-8")
    print(f"  精选横幅：{len(items)} 条")


# ---------------------------------------------------------------- 落地页

def render_index(entries: list[dict], cfg: dict, base: str) -> None:
    """把插件列表注入 index.html 的标记区，避免页面和索引对不上。"""
    src = ROOT / "index.html"
    if not src.is_file():
        return

    html = src.read_text("utf-8")
    # 作者署名由 config.json 驱动，页脚不用改两处
    rep = cfg.get("repo", {})
    html = html.replace("{{AUTHOR}}", rep.get("author", ""))
    html = html.replace("{{CONTACT}}", rep.get("contact", ""))
    m = re.search(r"(<!-- PKG_LIST_START -->)(.*?)(<!-- PKG_LIST_END -->)", html, re.S)
    if not m:
        print("  index.html：没有找到 PKG_LIST 标记，跳过注入")
        (SITE / "index.html").write_text(html, "utf-8")
        return

    if entries:
        rows = []
        for e in entries:
            name = e.get("Name") or e["Package"]
            desc = (e.get("Description") or "").splitlines()[0]
            rows.append(
                "        <li class=\"pkg-item\">\n"
                "          <div class=\"pkg-head\">\n"
                f"            <strong>{_esc(name)}</strong>\n"
                f"            <span class=\"pkg-meta\">v{_esc(e.get('Version',''))} · {_esc(e.get('Architecture',''))}</span>\n"
                "          </div>\n"
                f"          <p class=\"pkg-desc\">{_esc(desc)}</p>\n"
                "        </li>")
        block = "\n      <ul class=\"pkg-list\">\n" + "\n".join(rows) + "\n      </ul>\n      "
    else:
        block = ('\n      <p class="pkg-empty">暂时还没有收录插件。'
                 '把 .deb 放进 <code>debs/</code> 并推送到 main，这里会自动出现。</p>\n      ')

    html = html[:m.start(2)] + block + html[m.end(2):]
    (SITE / "index.html").write_text(html, "utf-8")
    print(f"  index.html：注入 {len(entries)} 个插件")


def _esc(s: str) -> str:
    return (s.replace("&", "&amp;").replace("<", "&lt;")
             .replace(">", "&gt;").replace('"', "&quot;"))


# ---------------------------------------------------------------- 主流程

def copy_static() -> list[Path]:
    copied: list[Path] = []

    icon = ROOT / "CydiaIcon.png"
    if icon.is_file():
        shutil.copy2(icon, SITE / "CydiaIcon.png")
        copied.append(SITE / "CydiaIcon.png")

    for name in ("CNAME", ".nojekyll"):
        f = ROOT / name
        if f.is_file():
            shutil.copy2(f, SITE / name)

    debdir = ROOT / "debs"
    if debdir.is_dir():
        for d in sorted(debdir.glob("*.deb")):
            shutil.copy2(d, SITE / "debs" / d.name)

    for sub in ("depictions", "icons", "screenshots", "featured"):
        src = ROOT / sub
        if src.is_dir():
            shutil.copytree(src, SITE / sub, dirs_exist_ok=True)

    return copied


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-url", default="",
                    help="源的对外地址，例如 https://sidevoicerepo.github.io")
    ap.add_argument("--clean", action="store_true", help="先清空 _site/")
    args = ap.parse_args()

    cfg = load_config()
    base = (args.base_url or os.environ.get("BASE_URL", "")).rstrip("/")
    if not base:
        sys.exit("必须指定 --base-url（或环境变量 BASE_URL），"
                 "否则图标和 depiction 的地址会是错的")

    if args.clean and SITE.exists():
        shutil.rmtree(SITE)
    (SITE / "debs").mkdir(parents=True, exist_ok=True)
    (SITE / "depictions").mkdir(parents=True, exist_ok=True)

    print(f"源地址：{base}")
    print("构建：")

    static = copy_static()
    entries = decorate(parse_debs(), cfg, base)
    index_files = write_packages(entries)

    # Release 的校验和覆盖静态资源 + 索引，但不包含 Release 自己
    hashed = [p for p in static if p.is_file()] + index_files
    write_release(cfg, hashed)
    sign(cfg, hashed)

    write_featured(cfg, base, entries)
    render_index(entries, cfg, base)

    # 公钥在 sign() 里写入，这里补算后确保它也在 _site 里（不需要进 Release）
    print("\n产物：")
    for p in sorted(SITE.rglob("*")):
        if p.is_file():
            print(f"  {p.relative_to(SITE).as_posix():<44} {p.stat().st_size:>9,} B")

    if not entries:
        print("\n注意：debs/ 里没有 .deb，Packages 是空的 —— "
              "客户端加进源也看不到任何插件。")
    return 0


if __name__ == "__main__":
    sys.exit(main())