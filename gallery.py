#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
画廊工具 —— 按文件夹把图转成 WebP，按「年-月/板块」归档。

结构：
    画廊/
    ├── 待处理/              按板块放图，脚本只认这里的子文件夹
    │   ├── 照片/
    │   ├── 插画/
    │   └── netmeme/
    ├── 2026-11/
    │   ├── 照片/
    │   ├── 插画/
    │   ├── netmeme/
    │   └── _清单.md        每个板块一份
    └── gallery.py

用法（在画廊根目录下）：
    python gallery.py              # 处理「待处理/」，成功转换的原图会被删掉
    python gallery.py --keep       # 保留原图
    python gallery.py --dry        # 只看会怎么转，不落盘也不删
    python gallery.py --quality 82 --max-width 1920

认的文件夹名：
    照片 / photo / photos        → 照片
    插画 / art / illustration    → 插画
    netmeme / meme / 表情包 / 网图 → netmeme（页面上写「网图 + meme」）
其它文件夹名会原样当成板块名用。
"""
import argparse
import hashlib
import os
import shutil
import sys
import time

try:
    from PIL import Image, ImageOps
except ImportError:
    sys.exit("缺 Pillow：pip install Pillow")

# ============ 配置：换个站只用改这一段 ============
# 板块：左边是文件夹名（也是 URL 里那一段），右边是页面上显示的标题。
BOARD_TITLES = {"照片": "照片", "插画": "插画", "netmeme": "网图 + meme"}

# 别名：用户文件夹可能叫什么。左边写进 BOARD_TITLES 里的名字，右边列各种叫法。
ALIASES = {
    "照片": ["照片", "photo", "photos", "相片"],
    "插画": ["插画", "art", "illustration", "artwork"],
    "netmeme": ["netmeme", "meme", "表情包", "网图", "网图表情包"],
}

# 图片仓库的 Pages 直链前缀（末尾不带斜杠）。
BASE_URL = "https://nyacchan.github.io/pics_for_blog"

# 博客站点里生成相册页的位置（Hexo 的 source 目录）。
SITE_ROOT = r"E:\blog\source"

# 相册大厅那一页，脚本会在里面找标记来填板块链接。
SITE_LEDGER = "box/gallery/index.md"
# ===================================================

SUFFIXES = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp", ".tif", ".tiff"}
ROOT = os.path.dirname(os.path.abspath(__file__))


def _resolve_board(name):
    """把用户建的文件夹名映射成标准板块名；认不出就原样用。"""
    key = name.lower().strip()
    for board, names in ALIASES.items():
        if key in [n.lower() for n in names]:
            return board
    return name


def human_size(n):
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024:
            return f"{n:.0f}{unit}" if unit == "B" else f"{n:.1f}{unit}"
        n /= 1024
    return f"{n:.1f}TB"


def make_name(path, mtime):
    stamp = time.strftime("%Y%m%d-%H%M%S", time.localtime(mtime))
    stem = os.path.splitext(os.path.basename(path))[0]
    stem = "".join(c for c in stem if c.isalnum() or c in "-_ ").strip().replace(" ", "_")[:40]
    if not stem:
        stem = hashlib.md5(path.encode("utf-8", "ignore")).hexdigest()[:8]
    return f"{stamp}_{stem}.webp"


def convert(src, dst, max_width, quality, dry):
    try:
        with Image.open(src) as im:
            im.load()
    except Exception as e:
        return None, f"打不开：{e}"

    # 手机竖着拍的照片，像素其实是横着存的，真实方向写在 EXIF 里。
    # 不照着转回来，相册里就会出现一张躺倒的人。
    try:
        fix = ImageOps.exif_transpose(im)
        if fix is not None and fix.size != im.size:
            im = fix
    except Exception:
        pass  # EXIF 烂了就按原样转，不因为一行元数据把整张图丢了

    orig_size = os.path.getsize(src)
    w, h = im.size
    if getattr(im, "is_animated", False):
        im.seek(0)

    if im.mode in ("RGBA", "LA", "P"):
        im = im.convert("RGBA")
        has_alpha = True
    else:
        im = im.convert("RGB")
        has_alpha = False

    if w > max_width:
        ratio = max_width / float(w)
        im = im.resize((max_width, max(1, int(h * ratio))), Image.LANCZOS)

    if dry:
        return None, f"{w}x{h} → 宽 {min(w, max_width)}（未落盘）"

    os.makedirs(os.path.dirname(dst), exist_ok=True)
    im.save(dst, "WEBP", quality=quality, method=6)
    new_size = os.path.getsize(dst)
    saved = (1 - new_size / orig_size) * 100 if orig_size else 0
    note = f"{human_size(orig_size)} → {human_size(new_size)}（省 {saved:.0f}%）"
    if has_alpha:
        note += " · 带透明"
    return new_size, note


def append_manifest(folder, month, board, line):
    path = os.path.join(folder, "_清单.md")
    new_file = not os.path.exists(path)
    with open(path, "a", encoding="utf-8") as f:
        if new_file:
            f.write(f"# {month} · {BOARD_TITLES.get(board, board)}\n\n")
            f.write("| 文件 | 尺寸 | 备注 | 来源 |\n|---|---|---|---|\n")
        f.write(line + "\n")


def suspicious_name(name):
    """文件夹名会不会在网址里出问题：空格、#、?、% 或者中文标点，都会拼出歪链接。"""
    bad = set(' #?%&+\\/:*"<>|')
    if any(c in bad for c in name):
        return True
    if name.startswith(".") or name.endswith(".") or name.endswith(" "):
        return True
    return False


def collect(src):
    """只往下翻一层子文件夹；根目录的图不算"""
    items, stray = [], []
    for name in sorted(os.listdir(src)):
        p = os.path.join(src, name)
        if os.path.isdir(p):
            board = _resolve_board(name)
            for sub in sorted(os.listdir(p)):
                sp = os.path.join(p, sub)
                if os.path.isfile(sp) and os.path.splitext(sub)[1].lower() in SUFFIXES:
                    items.append((sp, board))
        elif os.path.isfile(p) and os.path.splitext(name)[1].lower() in SUFFIXES:
            stray.append(name)
    return items, stray


def make_index(month, site_root, base_url):
    """扫描某个月的板块目录，生成博客站内的三个相册页 markdown。"""
    src = os.path.join(ROOT, month)
    if not os.path.isdir(src):
        sys.exit(f"没有这个月：{src}")

    made = []
    for board in BOARD_TITLES:
        d = os.path.join(src, board)
        if not os.path.isdir(d):
            continue
        files = sorted(f for f in os.listdir(d) if f.lower().endswith(".webp"))
        if not files:
            continue
        title = BOARD_TITLES.get(board, board)
        lines = [
            "---",
            f"title: {title} · {month}",
            f"date: {time.strftime('%Y-%m-%d %H:%M:%S', time.localtime())}",
            "comments: false",
            "---",
            "",
            '<a class="gallery_link" href="/box/gallery/">{% label 🚙返回画廊大厅 green %}</a>',
            "",
            f"{{% tip info %}}{month} · {title}，共 {len(files)} 张。图存在独立仓库，点开可看大图。{{% endtip %}}",
            "",
            "{% gallery %}",
        ]
        for f in files:
            alt = os.path.splitext(f)[0]
            lines.append(f"![{alt}]({base_url}/{month}/{board}/{f})")
        lines += ["{% endgallery %}", ""]

        outdir = os.path.join(site_root, "box", "gallery", month, board)
        os.makedirs(outdir, exist_ok=True)
        with open(os.path.join(outdir, "index.md"), "w", encoding="utf-8") as fh:
            fh.write("\n".join(lines))
        made.append(f"/box/gallery/{month}/{board}/  ({len(files)} 张)")
        made.append(f"    COVER {board} {base_url}/{month}/{board}/{files[-1]}")

    if made:
        print(f"{month} 生成 {len(made)} 页：")
        for m in made:
            print("  " + m)
    else:
        print(f"{month} 下还没有任何图。")
    return made


def main():
    ap = argparse.ArgumentParser(description="画廊批量转 WebP")
    ap.add_argument("--src", default=os.path.join(ROOT, "待处理"), help="源目录，默认 待处理")
    ap.add_argument("--out", default=ROOT, help="输出根目录")
    ap.add_argument("--quality", type=int, default=85, help="WebP 质量 1-100，默认 85")
    ap.add_argument("--max-width", type=int, default=1600, help="最大宽度，默认 1600")
    ap.add_argument("--keep", action="store_true", help="保留原图（默认转换成功后删除）")
    ap.add_argument("--dry", action="store_true", help="只打印，不落盘也不删")
    ap.add_argument("--strict-names", action="store_true",
                    help="板块文件夹名里有空格、#、? 之类会在网址里出问题的字符时，直接停下")
    ap.add_argument("--make-index", nargs="?", const="THIS_MONTH", metavar="YYYY-MM",
                    help="生成该月三个板块的博客相册页，不处理图片；不写参数就是当月")
    ap.add_argument("--site", default=SITE_ROOT, help="博客 source 目录")
    ap.add_argument("--base-url", default=BASE_URL, help="图片仓库 Pages 地址")
    args = ap.parse_args()

    if args.make_index:
        month = args.make_index
        if month == "THIS_MONTH":
            month = time.strftime("%Y-%m", time.localtime())
        make_index(month, args.site, args.base_url.rstrip('/'))
        return

    src = args.src
    if not os.path.isdir(src):
        sys.exit(f"源目录不存在：{src}")

    items, stray = collect(src)

    # 名字会在网址里出问题的板块，单独拎出来说一声。
    odd = sorted({board for _, board in items if suspicious_name(board)})
    if odd:
        print("注意：这些板块文件夹的名字进了网址会出问题（空格、#、?、中文标点之类），"
              "相册页里的链接可能是歪的：")
        for b in odd:
            print(f"  · {b}")
        print("改名成字母数字下划线最稳，比如「网图_meme」。\n")
        if args.strict_names:
            sys.exit("--strict-names：名字不干净就不往下走了，改完名再跑。")

    if stray:
        print(f"注意：{len(stray)} 张图直接放在 {src} 根目录，没有归类，脚本不动它们：")
        for s in stray[:10]:
            print(f"  · {s}")
        if len(stray) > 10:
            print(f"  …还有 {len(stray) - 10} 张")
        print("先把它们放进 照片/、插画/、netmeme/ 任意一个再跑。\n")

    if not items:
        print(f"{src} 里没有可分板块的图片。")
        return

    done, failed, total_before, total_after = 0, 0, 0, 0
    undeleted = []
    for p, board in items:
        # 归档月份按「处理当天」算：陈年老图也归到这次处理所在的月份
        mtime = time.time()
        month = time.strftime("%Y-%m", time.localtime(mtime))
        folder = os.path.join(args.out, month, board)
        name = make_name(p, mtime)
        dst = os.path.join(folder, name)
        before = os.path.getsize(p)
        size, note = convert(p, dst, args.max_width, args.quality, args.dry)
        if size is None and "打不开" in note:
            print(f"[跳过] {os.path.basename(p)} {note}")
            failed += 1
            continue
        print(f"[{month}/{board}] {os.path.basename(p)} → {name}  {note}")
        if not args.dry and size:
            w, h = Image.open(dst).size
            origin = os.path.basename(p)
            append_manifest(folder, month, board, f"| {name} | {w}x{h} |  | {origin} |")
            done += 1
            total_before += before
            total_after += size
            if not args.keep:
                try:
                    os.remove(p)
                except OSError:
                    undeleted.append(os.path.basename(p))

    if not args.dry:
        saved = (1 - total_after / total_before) * 100 if total_before else 0
        print(f"\n完成 {done} 张，失败 {failed} 张。"
              f"总体积 {human_size(total_before)} → {human_size(total_after)}（省 {saved:.0f}%）")
        if not args.keep:
            if undeleted:
                print(f"\n{len(undeleted)} 张原图没删掉（多半是被别的程序占着，比如看图软件或资源管理器预览）。"
                      f"关掉那些窗口再跑一次，或者手动清 待处理/。")
            else:
                print("原图已删（想留着就加 --keep）。")


if __name__ == "__main__":
    main()