"""批量编译 docs/images/ModernC/tikz/fig_*.tex -> ../fig_*.svg (+ 可选 QA PNG)。"""
from __future__ import annotations
import argparse, concurrent.futures, pathlib, shutil, subprocess, sys, tempfile

HERE = pathlib.Path(__file__).resolve().parent
OUT_SVG = HERE.parent


def compile_one(
    tex_path: pathlib.Path,
    png_dir: pathlib.Path | None,
    dpi: int,
    pdf_dir: pathlib.Path | None = None,
    write_svg: bool = True,
    force: bool = False,
) -> tuple[str, bool, str]:
    name = tex_path.stem
    style_path = HERE / "modernc_style.tex"
    src_mtime = max(tex_path.stat().st_mtime, style_path.stat().st_mtime)
    targets: list[pathlib.Path] = []
    if write_svg:
        targets.append(OUT_SVG / f"{name}.svg")
    if pdf_dir is not None:
        targets.append(pdf_dir / f"{name}.pdf")
    if png_dir is not None:
        targets.append(png_dir / f"{name}.png")
    if not force and targets and all(t.exists() and t.stat().st_mtime >= src_mtime for t in targets):
        return (name, True, "cached (up to date)")
    with tempfile.TemporaryDirectory(prefix=f"mc_{name}_") as td:
        tdp = pathlib.Path(td)
        # 复制共享样式与目标 tex
        shutil.copy2(style_path, tdp / "modernc_style.tex")
        shutil.copy2(tex_path, tdp / tex_path.name)
        r1 = subprocess.run(
            ["xelatex", "-interaction=nonstopmode", "-halt-on-error", tex_path.name],
            cwd=tdp, capture_output=True, text=True, encoding="utf-8", errors="replace",
        )
        if r1.returncode != 0:
            tail = "\n".join(r1.stdout.splitlines()[-25:])
            return (name, False, f"xelatex failed:\n{tail}")
        pdf_file = tdp / f"{name}.pdf"
        if pdf_dir is not None:
            shutil.copy2(pdf_file, pdf_dir / f"{name}.pdf")
        if not write_svg and png_dir is None:
            sz = pdf_file.stat().st_size
            return (name, True, f"{sz // 1024:3d} KB  (pdf)")
        svg_out = OUT_SVG / f"{name}.svg"
        try:
            import pymupdf
            doc = pymupdf.open(str(pdf_file))
            pg = doc[0]
            if write_svg:
                svg_txt = pg.get_svg_image(text_as_path=True)
                svg_out.write_text(svg_txt, encoding="utf-8", newline="\n")
            rect = f"{pg.rect.width:.0f}x{pg.rect.height:.0f}pt"
            if png_dir is not None:
                pg.get_pixmap(dpi=dpi).save(str(png_dir / f"{name}.png"))
            doc.close()
        except ImportError:
            if write_svg:
                r2 = subprocess.run(
                    ["dvisvgm", "--pdf", "--no-fonts", "--exact-bbox", "--precision=2", "-o", str(svg_out), str(pdf_file)],
                    cwd=tdp, capture_output=True, text=True, encoding="utf-8", errors="replace",
                )
                if r2.returncode != 0 or not svg_out.exists():
                    return (name, False, f"dvisvgm failed: {r2.stderr[:300]}")
            rect = "dvisvgm"
        sz = svg_out.stat().st_size if write_svg else pdf_file.stat().st_size
        return (name, True, f"{sz // 1024:3d} KB  ({rect})")

def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("names", nargs="*", help="指定图名（不含 .tex），留空编译全部 fig_*.tex")
    ap.add_argument("--png-dir", type=pathlib.Path, default=None, help="额外渲染 PNG 供视觉 QA")
    ap.add_argument("--pdf-dir", type=pathlib.Path, default=None, help="输出独立矢量 PDF（供 XeLaTeX 书稿直接复用）")
    ap.add_argument("--no-svg", action="store_true", help="跳过 SVG 输出（仅生成 PDF/PNG）")
    ap.add_argument("--force", action="store_true", help="忽略时间戳缓存强制重编")
    ap.add_argument("--dpi", type=int, default=160)
    ap.add_argument("-j", "--jobs", type=int, default=4)
    args = ap.parse_args()
    if args.png_dir:
        args.png_dir.mkdir(parents=True, exist_ok=True)
    if args.pdf_dir:
        args.pdf_dir.mkdir(parents=True, exist_ok=True)
    if args.names:
        files = [HERE / (n if n.endswith(".tex") else f"{n}.tex") for n in args.names]
    else:
        files = sorted(HERE.glob("fig_*.tex"))
    ok = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as ex:
        futs = [
            ex.submit(compile_one, f, args.png_dir, args.dpi, args.pdf_dir, not args.no_svg, args.force)
            for f in files
        ]
        for fut in concurrent.futures.as_completed(futs):
            name, success, msg = fut.result()
            status = "OK  " if success else "FAIL"
            print(f"[{status}] {name:<14} {msg}")
            if success:
                ok += 1
    print(f"Summary: {ok}/{len(files)} compiled.")
    return 0 if ok == len(files) else 1

if __name__ == "__main__":
    sys.exit(main())
