# 《Modern C》（第 3 版 · C23）XeLaTeX 独立 PDF 排版本

本目录包含将 `docs/教程/ModernC/*.md` 译稿与 `docs/images/ModernC/tikz/fig_*.tex` 全部 26 份 TikZ 矢量插图源码自动编译为独立 PDF 图书的 XeLaTeX 模板。

## 目录结构

- `preamble.tex`：统一导言区（`ctexbook`、A4 五号字、与 TikZ 一致的配色体系、`fvextra` 代码高亮、`tcolorbox` 教学框、Unicode 字符映射、`hyperref` 书签与交叉链接）。
- `cover.tex`：TikZ 矢量封面页与版权/许可说明页。
- `build/`（已被 `.gitignore` 忽略）：自动生成的矢量插图 PDF、章节 `.tex`、编译中间文件及最终产物 `ModernC_zh.pdf`。

## 构建方式

### 依赖

- Python 3.10+（仅用标准库即可运行；额外导出 SVG/PNG 才需 `pymupdf`）
- TeX 发行版（需含 `xelatex`、`ctexbook`、`notocjksc`、`tcolorbox`、`fvextra`、`booktabs`、`longtable`、`tikz`、`ulem`、`needspace`、`hyperref`、`bookmark`）
- 字体：思源黑体（`notocjksc` 静态 OpenType `NotoSansCJKsc-Regular.otf` / `NotoSansCJKsc-Bold.otf`，缺失时回落 `Microsoft YaHei`）、`Segoe UI`、`Consolas`、`Malgun Gothic`、`Segoe UI Symbol`

### 命令

在仓库根目录执行：

```bash
pnpm run modernc:book
```

或直接调用 Python 脚本：

```bash
python scripts/modernc-build-book.py              # 增量编译插图并生成 build/ModernC_zh.pdf
python scripts/modernc-build-book.py --force-figs # 强制重编全部 26 张 TikZ 矢量 PDF
python scripts/modernc-build-book.py --tex-only   # 仅生成 .tex 源码，不调用 xelatex
python scripts/modernc-build-book.py --passes 2   # 指定 xelatex 编译遍数（默认 3）
```

## 许可提示

原书 `modernC.pdf` 的 HAL 封面标注 CC BY-NC 4.0，正文版权页标注 CC BY-NC-ND 4.0（Manning ISBN 9781633437777）。在获得原作者与出版方明确许可前，本译稿与生成的 PDF 仅供个人学习与研究参考。
