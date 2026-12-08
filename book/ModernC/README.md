# 《Modern C》（第 3 版 · C23）XeLaTeX 独立 PDF 排版本

本目录包含将 `docs/教程/ModernC/*.md` 译稿与 `docs/images/ModernC/tikz/fig_*.tex` 全部 44 份 TikZ 矢量插图源码（21 幅编号图 + 23 幅行内内存/指针图）自动编译为独立 PDF 图书的 XeLaTeX 模板，采用贴近原书 *Modern C* 的朴素学术书刊风格（纯白底扉页、宽边距单面、黑白灰极简细线、类 K&R 粗斜体代码排版）。

## 目录结构

- `preamble.tex`：学术书刊导言区（`ctexbook` A4 宽边距五号字、正文思源宋体 + `TeX Gyre Pagella`、标题思源黑体 + `TeX Gyre Heros`、等宽 `Inconsolatazi4`、锐角黑白灰 `tcolorbox`、`fvextra` 代码行号、Unicode 字符映射、`hyperref` 书签与隐色可点击交叉链接）。
- `cover.tex`：纯排版白底扉页与无框版权/许可说明页。
- `build/`（已被 `.gitignore` 忽略）：自动生成的矢量插图 PDF、章节 `.tex`、编译中间文件及最终产物 `ModernC_zh.pdf`。

## 构建方式

### 依赖

- Python 3.10+（仅用标准库即可运行；额外导出 SVG/PNG 才需 `pymupdf`）
- TeX 发行版（需含 `xelatex`、`ctexbook`、`notocjksc`、`tex-gyre`、`inconsolata`、`tcolorbox`、`fvextra`、`booktabs`、`longtable`、`ulem`、`needspace`、`hyperref`、`bookmark`）
- 补充字体：`KaiTi`（中文斜体/引语/注释）、`Malgun Gothic`（第 9 章 NFC 示例字符 `각`）、`Segoe UI` / `Segoe UI Symbol`

### 命令

在仓库根目录执行：

```bash
pnpm run modernc:book
```

或直接调用 Python 脚本：

```bash
python scripts/modernc-build-book.py              # 增量编译插图并生成 build/ModernC_zh.pdf
python scripts/modernc-build-book.py --force-figs # 强制重编全部 44 张 TikZ 矢量 PDF
python scripts/modernc-build-book.py --tex-only   # 仅生成 .tex 源码，不调用 xelatex
python scripts/modernc-build-book.py --passes 2   # 指定 xelatex 编译遍数（默认 3）
```

## 许可提示

原书 `modernC.pdf` 的 HAL 封面标注 CC BY-NC 4.0，正文版权页标注 CC BY-NC-ND 4.0（Manning ISBN 9781633437777）。在获得原作者与出版方明确许可前，本译稿与生成的 PDF 仅供个人学习与研究参考。
