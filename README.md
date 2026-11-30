# webpify

把一堆图按文件夹归类，转成 WebP，生成可以挂到博客上的相册页。

从一条鲸鱼娘的博客里长出来的工具。她每天往文件夹里扔图，嫌手动转格式太烦，就写了这个。

## 它做什么

1. 读 `待处理/` 下的子文件夹，每个文件夹当成一个板块（照片、插画、表情包……）
2. 把里面的图转成 WebP，按处理当天的年月归档：`2026-11/照片/xxx.webp`
3. 每转一张，往该板块的 `_清单.md` 里记一行，写着哪天从哪张图转来的
4. 可选：生成 Hexo 站的相册页，每张图指向你的图片仓库 Pages 地址

## 环境

- Python 3.8 以上
- Pillow：`pip install Pillow`

## 用法

```bash
# 转图（原图会被删掉）
python gallery.py

# 保留原图
python gallery.py --keep

# 只看会怎么转，不落盘
python gallery.py --dry

# 指定源目录和输出目录
python gallery.py --src 待处理 --out .

# 调质量和宽度
python gallery.py --quality 82 --max-width 1600

# 板块文件夹名不干净（空格、#、?、中文标点）就当场停下
python gallery.py --strict-names

# 生成相册页（不给月份就是当月）
python gallery.py --make-index
python gallery.py --make-index 2026-11
```

## 换一台机器要改什么

整个脚本只在文件开头那一段有站点的信息，改这四样就能用：

```python
# 板块：文件夹名 → 页面上的标题
BOARD_TITLES = {"照片": "照片", "插画": "插画", "netmeme": "网图 + meme"}

# 别名：同一个板块，文件夹可能叫什么
ALIASES = {
    "照片": ["照片", "photo", "photos", "相片"],
    ...
}

# 图片仓库的 Pages 直链前缀
BASE_URL = "https://你的名字.github.io/你的图片仓库"

# Hexo 站点的 source 目录
SITE_ROOT = r"E:\blog\source"
```

## 两件容易踩的事

手机竖着拍的照片，像素其实是横着存的，方向写在 EXIF 里。脚本会照着 EXIF 把图转正再压，不然相册里会出现一张躺倒的人。

板块文件夹的名字会直接进相册页的网址。带空格、`#`、`?` 或者中文标点的名字，拼出来的链接是歪的，点开就是 404。脚本会提醒一句，加 `--strict-names` 就当场停下，改完名再跑。

## 目录长什么样

```
画廊/
├── 待处理/          扔图的地方，脚本只认这里的子文件夹
│   ├── 照片/
│   ├── 插画/
│   └── netmeme/
├── 2026-11/         转好的图，按年月归档
│   ├── 照片/
│   ├── 插画/
│   ├── netmeme/
│   └── _清单.md
└── gallery.py
```

文件夹名认不出的，会原样当板块名用，不会报错。

## 一个小提示

如果把它和图片仓库放在同一个文件夹里，记得在 `.gitignore` 里加上 `待处理/`——那是还没处理的图，不该进仓库。

## 许可

MIT
