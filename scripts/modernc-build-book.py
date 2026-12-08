#!/usr/bin/env python3
"""将《Modern C》（第 3 版 · C23）Markdown 译稿与 26 份 TikZ 源码编译为独立 XeLaTeX PDF。"""
from __future__ import annotations

import argparse
import collections
import pathlib
import re
import shutil
import subprocess
import sys
import unicodedata
from dataclasses import dataclass

ROOT = pathlib.Path(__file__).resolve().parent.parent
MC_DIR = ROOT / "docs" / "教程" / "ModernC"
TIKZ_DIR = ROOT / "docs" / "images" / "ModernC" / "tikz"
BOOK_DIR = ROOT / "book" / "ModernC"
BUILD_DIR = BOOK_DIR / "build"
FIGS_PDF_DIR = BUILD_DIR / "figs"
CHAPS_TEX_DIR = BUILD_DIR / "chapters"

# 严格按照目录顺序编排（30 篇）
BOOK_ORDER: list[tuple[str, str, dict]] = [
    ("前言", "front", {"tag": "PREFACE", "title": "前言"}),
    ("00_邂逅", "level", {"num": 0, "zh": "邂逅", "en": "Encounter"}),
    ("01_入门", "chapter", {"num": 1}),
    ("02_程序的基本结构", "chapter", {"num": 2}),
    ("Level1_相识", "level", {"num": 1, "zh": "相识", "en": "Acquaintance"}),
    ("03_一切都与控制有关", "chapter", {"num": 3}),
    ("04_表达计算", "chapter", {"num": 4}),
    ("05_基本值与数据", "chapter", {"num": 5}),
    ("06_派生数据类型", "chapter", {"num": 6}),
    ("07_函数", "chapter", {"num": 7}),
    ("08_C库函数", "chapter", {"num": 8}),
    ("Level2_相知", "level", {"num": 2, "zh": "相知", "en": "Cognition"}),
    ("09_风格", "chapter", {"num": 9}),
    ("10_组织与文档", "chapter", {"num": 10}),
    ("11_指针", "chapter", {"num": 11}),
    ("12_C内存模型", "chapter", {"num": 12}),
    ("13_存储", "chapter", {"num": 13}),
    ("14_进阶处理与输入输出", "chapter", {"num": 14}),
    ("15_程序故障", "chapter", {"num": 15}),
    ("Level3_深入", "level", {"num": 3, "zh": "深入", "en": "Experience"}),
    ("16_性能", "chapter", {"num": 16}),
    ("17_类函数宏", "chapter", {"num": 17}),
    ("18_类型泛型编程", "chapter", {"num": 18}),
    ("19_控制流的变化", "chapter", {"num": 19}),
    ("20_线程", "chapter", {"num": 20}),
    ("21_原子访问与内存一致性", "chapter", {"num": 21}),
    ("技术附录", "appendix", {"tag": "APPENDIX", "title": "技术附录"}),
    ("要点汇总", "takeaways", {"tag": "TAKEAWAYS", "title": "要点汇总"}),
    ("参考文献", "bib", {"tag": "BIBLIOGRAPHY", "title": "参考文献"}),
    ("索引", "index", {"tag": "INDEX", "title": "索引"}),
]

# ---------- VitePress 标题锚点算法 ----------
_COMBINING_RE = re.compile(r"[\u0300-\u036f]")
_CTRL_RE = re.compile(r"[\u0000-\u001f]")
_SLUG_SEP_RE = re.compile(r"""[\s~`!@#$%^&*()\-_+=[\]{}|\\;:"'“”‘’<>,.?/]+""")
_SLUG_EXT_SEP_RE = re.compile(r"""[\s~`!@#$%^&*()\-_+=[\]{}|\\;:"'“”‘’<>,.?/：；（）【】《》！？，。—–]+""")


def heading_plain_text(src: str) -> str:
    s = re.sub(r"`([^`]*)`", r"\1", src)
    s = re.sub(r"\*\*|__", "", s)
    s = re.sub(r"<[^>]+>", "", s)
    s = s.replace("&lt;", "<").replace("&gt;", ">").replace("&amp;", "&")
    return s.strip()


def vp_slugify(text: str, extended: bool = False) -> str:
    s = unicodedata.normalize("NFKD", text)
    s = _COMBINING_RE.sub("", s)
    s = _CTRL_RE.sub("", s)
    s = (_SLUG_EXT_SEP_RE if extended else _SLUG_SEP_RE).sub("-", s)
    s = re.sub(r"-{2,}", "-", s).strip("-")
    s = re.sub(r"^(\d)", r"_\1", s)
    return s.lower()


# ---------- C23 与汇编语法高亮词表 ----------
C_KEYWORDS = {
    "alignas", "alignof", "auto", "bool", "break", "case", "char", "const",
    "constexpr", "continue", "default", "do", "double", "else", "enum",
    "extern", "false", "float", "for", "goto", "if", "inline", "int", "long",
    "nullptr", "register", "restrict", "return", "short", "signed", "sizeof",
    "static", "static_assert", "struct", "switch", "thread_local", "true",
    "typedef", "typeof", "typeof_unqual", "union", "unsigned", "void",
    "volatile", "while",
    "_Alignas", "_Alignof", "_Atomic", "_BitInt", "_Bool", "_Complex",
    "_Decimal128", "_Decimal32", "_Decimal64", "_Generic", "_Imaginary",
    "_Noreturn", "_Static_assert", "_Thread_local",
    "complex", "imaginary", "noreturn", "atomic_bool",
}

C_TYPES = {
    "size_t", "ptrdiff_t", "ssize_t", "rsize_t", "wchar_t", "char8_t",
    "char16_t", "char32_t", "wint_t", "mbstate_t", "max_align_t", "nullptr_t",
    "intptr_t", "uintptr_t", "intmax_t", "uintmax_t", "errno_t", "sig_atomic_t",
    "int8_t", "int16_t", "int32_t", "int64_t",
    "uint8_t", "uint16_t", "uint32_t", "uint64_t",
    "int_least8_t", "int_least16_t", "int_least32_t", "int_least64_t",
    "uint_least8_t", "uint_least16_t", "uint_least32_t", "uint_least64_t",
    "int_fast8_t", "int_fast16_t", "int_fast32_t", "int_fast64_t",
    "uint_fast8_t", "uint_fast16_t", "uint_fast32_t", "uint_fast64_t",
    "FILE", "fpos_t", "time_t", "clock_t", "div_t", "ldiv_t", "lldiv_t",
    "jmp_buf", "va_list", "thrd_t", "mtx_t", "cnd_t", "tss_t", "once_flag",
    "memory_order", "atomic_flag", "atomic_size_t", "atomic_int", "atomic_uint",
    "fenv_t", "fexcept_t", "locale_t",
}

C_TOK_RE = re.compile(
    r"(?P<blk_open>/\*)"
    r"|(?P<line_cmt>//.*$)"
    r'|(?P<str>(?:u8|[uUL])?"(?:\\.|[^"\\])*")'
    r"|(?P<chr>(?:u8|[uUL])?'(?:\\.|[^'\\])*')"
    r"|(?P<attr>\[\[[^\]]+\]\])"
    r"|(?P<num>\b(?:0[xX][0-9a-fA-F']+(?:\.[0-9a-fA-F']*)?(?:[pP][+-]?[0-9']+)?|0[bB][01']+|[0-9][0-9']*(?:\.[0-9']*)?(?:[eE][+-]?[0-9']+)?)[uUlLfFdDwWbB]*\b)"
    r"|(?P<ident>\b[A-Za-z_][A-Za-z0-9_]*\b)"
)

ASM_TOK_RE = re.compile(
    r"(?P<cmt>#.*$)"
    r'|(?P<str>"(?:\\.|[^"\\])*")'
    r"|(?P<reg>%[a-zA-Z0-9]+)"
    r"|(?P<imm>\$[^\s,;]+)"
    r"|(?P<dir>\.[A-Za-z_][A-Za-z0-9_]*)"
)

ANSI_ESC_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")


VERB_UNICODE = {
    "─": r"\mcboxh{}",
    "┌": r"\mcboxtl{}",
    "┐": r"\mcboxtr{}",
    "→": r"\mcvmath{\rightarrow}",
    "←": r"\mcvmath{\leftarrow}",
    "↓": r"\mcvmath{\downarrow}",
    "↑": r"\mcvmath{\uparrow}",
    "⊆": r"\mcvmath{\subseteq}",
    "∈": r"\mcvmath{\in}",
    "±": r"\mcvmath{\pm}",
    "×": r"\mcvmath{\times}",
    "−": r"\mcvmath{-}",
    "≥": r"\mcvmath{\ge}",
    "≤": r"\mcvmath{\le}",
    "≠": r"\mcvmath{\ne}",
    "≈": r"\mcvmath{\approx}",
    "π": r"\mcvmath{\pi}",
    "Σ": r"\mcvmath{\Sigma}",
    "𝜀": r"\mcvmath{\varepsilon}",
    "§": r"\mbox{\textsection}",
    "©": r"\mbox{\textcopyright}",
    "★": r'\mcvsym{"2605}',
    "✖": r'\mcvsym{"2716}',
    "✓": r"\mcvmath{\checkmark}",
    "ɛ": r'\mcvipa{"025B}',
    "ʊ": r'\mcvipa{"028A}',
    "⁰": r"\mcvsup{0}", "¹": r"\mcvsup{1}", "²": r"\mcvsup{2}", "³": r"\mcvsup{3}",
    "⁴": r"\mcvsup{4}", "⁵": r"\mcvsup{5}", "⁶": r"\mcvsup{6}", "⁷": r"\mcvsup{7}",
    "⁸": r"\mcvsup{8}", "⁹": r"\mcvsup{9}", "⁻": r"\mcvsup{-}",
    "ⁱ": r"\mcvsup{i}", "ᵉ": r"\mcvsup{e}", "ᵏ": r"\mcvsup{k}",
    "₀": r"\mcvsub{0}", "₁": r"\mcvsub{1}", "₂": r"\mcvsub{2}", "₃": r"\mcvsub{3}",
    "ᵢ": r"\mcvsub{i}", "ₖ": r"\mcvsub{k}",
}


def esc_verb(s: str) -> str:
    """转义 Verbatim (commandchars=\\\\\\{\\}) 中的字面控制字符与特殊 Unicode 符号。"""
    out: list[str] = []
    for ch in s:
        if ch == "\\":
            out.append(r"\mcbs{}")
        elif ch == "{":
            out.append(r"\mclb{}")
        elif ch == "}":
            out.append(r"\mcrb{}")
        elif ch in VERB_UNICODE:
            out.append(VERB_UNICODE[ch])
        else:
            out.append(ch)
    return "".join(out)


def highlight_c_lines(lines: list[str]) -> list[str]:
    out: list[str] = []
    in_blk = False
    for raw in lines:
        line = ANSI_ESC_RE.sub("", raw)
        if not line:
            out.append("")
            continue
        pos = 0
        n = len(line)
        parts: list[str] = []

        if not in_blk:
            m_pp = re.match(
                r"^(\s*#\s*(?:include|embed|define|undef|if|ifdef|ifndef|elif|elifdef|elifndef|else|endif|error|warning|pragma|line)\b)(.*)$",
                line,
            )
            if m_pp:
                parts.append(rf"\skw{{{esc_verb(m_pp.group(1))}}}")
                pos = len(m_pp.group(1))
                # #include <...> 中的尖括号路径
                if "include" in m_pp.group(1) or "embed" in m_pp.group(1):
                    m_hdr = re.match(r'^(\s*)(<[^>\n]+>|"[^"\n]+")', line[pos:])
                    if m_hdr:
                        parts.append(esc_verb(m_hdr.group(1)))
                        parts.append(rf"\sstr{{{esc_verb(m_hdr.group(2))}}}")
                        pos += len(m_hdr.group(0))

        while pos < n:
            if in_blk:
                end = line.find("*/", pos)
                if end == -1:
                    parts.append(rf"\scmt{{{esc_verb(line[pos:])}}}")
                    pos = n
                else:
                    parts.append(rf"\scmt{{{esc_verb(line[pos:end + 2])}}}")
                    pos = end + 2
                    in_blk = False
                continue
            m = C_TOK_RE.search(line, pos)
            if not m:
                parts.append(esc_verb(line[pos:]))
                break
            if m.start() > pos:
                parts.append(esc_verb(line[pos:m.start()]))
            kind = m.lastgroup
            tok = m.group(0)
            if kind == "blk_open":
                end = line.find("*/", m.end())
                if end == -1:
                    parts.append(rf"\scmt{{{esc_verb(line[m.start():])}}}")
                    in_blk = True
                    pos = n
                else:
                    parts.append(rf"\scmt{{{esc_verb(line[m.start():end + 2])}}}")
                    pos = end + 2
                continue
            elif kind == "line_cmt":
                parts.append(rf"\scmt{{{esc_verb(tok)}}}")
            elif kind in ("str", "chr"):
                parts.append(rf"\sstr{{{esc_verb(tok)}}}")
            elif kind == "attr":
                parts.append(rf"\sattr{{{esc_verb(tok)}}}")
            elif kind == "num":
                parts.append(rf"\snum{{{esc_verb(tok)}}}")
            elif kind == "ident":
                if tok in C_KEYWORDS:
                    parts.append(rf"\skw{{{esc_verb(tok)}}}")
                elif tok in C_TYPES:
                    parts.append(rf"\sty{{{esc_verb(tok)}}}")
                elif len(tok) >= 2 and tok.isupper() and not tok.startswith("__"):
                    parts.append(rf"\smac{{{esc_verb(tok)}}}")
                elif tok.startswith("__") and tok.endswith("__") and len(tok) > 4:
                    parts.append(rf"\smac{{{esc_verb(tok)}}}")
                else:
                    parts.append(esc_verb(tok))
            pos = m.end()
        out.append("".join(parts))
    return out


def highlight_asm_lines(lines: list[str]) -> list[str]:
    out: list[str] = []
    for raw in lines:
        line = ANSI_ESC_RE.sub("", raw)
        m_lbl = re.match(r"^(\s*[.A-Za-z_][.A-Za-z0-9_]*:)(.*)$", line)
        pos = 0
        parts: list[str] = []
        if m_lbl:
            parts.append(rf"\skw{{{esc_verb(m_lbl.group(1))}}}")
            pos = len(m_lbl.group(1))
        while pos < len(line):
            m = ASM_TOK_RE.search(line, pos)
            if not m:
                parts.append(esc_verb(line[pos:]))
                break
            if m.start() > pos:
                parts.append(esc_verb(line[pos:m.start()]))
            k, tok = m.lastgroup, m.group(0)
            if k == "cmt":
                parts.append(rf"\scmt{{{esc_verb(tok)}}}")
            elif k == "str":
                parts.append(rf"\sstr{{{esc_verb(tok)}}}")
            elif k == "reg":
                parts.append(rf"\sty{{{esc_verb(tok)}}}")
            elif k == "imm":
                parts.append(rf"\snum{{{esc_verb(tok)}}}")
            elif k == "dir":
                parts.append(rf"\smac{{{esc_verb(tok)}}}")
            pos = m.end()
        out.append("".join(parts))
    return out


# ---------- 普通文本与数学转义 ----------
MATH_UNICODE = {
    "−": "-", "≤": r"\le ", "≥": r"\ge ", "≠": r"\ne ",
    "×": r"\times ", "÷": r"\div ", "±": r"\pm ", "≈": r"\approx ",
    "→": r"\to ", "←": r"\leftarrow ", "⇒": r"\Rightarrow ", "⇔": r"\Leftrightarrow ",
    "∞": r"\infty ", "·": r"\cdot ", "∈": r"\in ", "∉": r"\notin ",
    "⊆": r"\subseteq ", "⊂": r"\subset ", "∩": r"\cap ", "∪": r"\cup ",
    "∅": r"\emptyset ", "π": r"\pi ", "μ": r"\mu ", "ε": r"\varepsilon ",
    "𝜀": r"\varepsilon ", "σ": r"\sigma ", "δ": r"\delta ", "λ": r"\lambda ",
    "η": r"\eta ", "κ": r"\kappa ", "Σ": r"\Sigma ", "Ω": r"\Omega ",
    "ℝ": r"\mathbb{R}", "ℕ": r"\mathbb{N}", "ℤ": r"\mathbb{Z}", "ℂ": r"\mathbb{C}",
    "𝒜": r"\mathcal{A}", "𝐀": r"\mathbf{A}", "𝑨": r"\bm{A}", "𝟎": r"\mathbf{0}",
    "ℑ": r"\mathfrak{I}", "ℜ": r"\mathfrak{R}",
    "⁰": "^{0}", "¹": "^{1}", "²": "^{2}", "³": "^{3}", "⁴": "^{4}",
    "⁵": "^{5}", "⁶": "^{6}", "⁷": "^{7}", "⁸": "^{8}", "⁹": "^{9}",
    "₀": "_{0}", "₁": "_{1}", "₂": "_{2}", "₃": "_{3}", "₄": "_{4}",
    "₅": "_{5}", "₆": "_{6}", "₇": "_{7}", "₈": "_{8}", "₉": "_{9}",
    "ᵢ": "_{i}", "ₖ": "_{k}", "ₚ": "_{p}",
}


def clean_math(s: str) -> str:
    for k, v in MATH_UNICODE.items():
        if k in s:
            s = s.replace(k, v)
    return s


def esc_tex(s: str, allow_brackets: bool = False) -> str:
    """将纯文本安全转义为 XeLaTeX 文本。"""
    out: list[str] = []
    for ch in s:
        if ch == "\\":
            out.append(r"\textbackslash{}")
        elif ch == "{":
            out.append(r"\{")
        elif ch == "}":
            out.append(r"\}")
        elif ch == "$":
            out.append(r"\$")
        elif ch == "&":
            out.append(r"\&")
        elif ch == "#":
            out.append(r"\#")
        elif ch == "%":
            out.append(r"\%")
        elif ch == "_":
            out.append(r"\_")
        elif ch == "^":
            out.append(r"\textasciicircum{}")
        elif ch == "~":
            out.append(r"\textasciitilde{}")
        elif ch == "<":
            out.append(r"\textless{}")
        elif ch == ">":
            out.append(r"\textgreater{}")
        elif ch == "|":
            out.append(r"\textbar{}")
        elif ch == "[" and not allow_brackets:
            out.append("{[}")
        elif ch == "]" and not allow_brackets:
            out.append("{]}")
        elif ch == "\u00a0":
            out.append("~")
        else:
            out.append(ch)
    res = "".join(out)
    # 防止 -- 在非破折号处误连（保留代码外普通连字符）
    return res


def esc_tex_code(s: str) -> str:
    """转义行内代码中的字符，同时在合适标点处允许断行（不吞掉其后空格，也不在末尾挂断行罚分）。"""
    out: list[str] = []
    n = len(s)
    for idx, ch in enumerate(s):
        can_break = idx + 1 < n and not s[idx + 1].isspace()
        if ch == "\\":
            out.append(r"\textbackslash{}")
        elif ch == "{":
            out.append(r"\{")
        elif ch == "}":
            out.append(r"\}")
        elif ch == "$":
            out.append(r"\$")
        elif ch == "&":
            out.append(r"\&")
        elif ch == "#":
            out.append(r"\#")
        elif ch == "%":
            out.append(r"\%")
        elif ch == "_":
            out.append(r"\_\allowbreak{}" if can_break else r"\_")
        elif ch == "^":
            out.append(r"\textasciicircum{}")
        elif ch == "~":
            out.append(r"\textasciitilde{}")
        elif ch == "<":
            out.append(r"\textless{}")
        elif ch == ">":
            out.append(r"\textgreater{}")
        elif ch == "|":
            out.append(r"\textbar{}")
        elif ch == "-":
            out.append(r"{-}")
        elif ch == "'":
            out.append("'")
        elif ch == "`":
            out.append(r"\textasciigrave{}")
        elif ch == '"':
            out.append('"')
        elif ch == "/":
            out.append(r"/\allowbreak{}" if can_break else "/")
        elif ch == ",":
            out.append(r",\allowbreak{}" if can_break else ",")
        elif ch == "[":
            out.append("{[}")
        elif ch == "]":
            out.append("{]}")
        else:
            out.append(ch)
    return "".join(out)


def esc_pdf_str(s: str) -> str:
    """生成 hyperref PDF 书签纯文本。"""
    s = heading_plain_text(s)
    s = re.sub(r"\$([^$]*)\$", r"\1", s)
    s = s.replace("\\", "").replace("{", "").replace("}", "").replace("#", "").replace("%", "").replace("_", " ")
    return s.strip()


def esc_url(u: str) -> str:
    return u.replace("%", r"\%").replace("#", r"\#").replace("_", r"\_").replace("&", r"\&")


# ---------- 全局锚点注册表 ----------
class AnchorRegistry:
    def __init__(self) -> None:
        self._counter = 0
        self.file_label: dict[str, str] = {}
        self.map: dict[tuple[str, str], str] = {}
        self.heading_labels: dict[tuple[str, int], str] = {}  # (stem, line_no_1based) -> label
        self.span_labels: dict[tuple[str, str], str] = {}     # (stem, span_id) -> label

    def _new_lbl(self, prefix: str = "mc") -> str:
        self._counter += 1
        return f"{prefix}:{self._counter:04d}"

    def scan_all(self) -> None:
        for stem, _kind, _meta in BOOK_ORDER:
            path = MC_DIR / f"{stem}.md"
            fl = self._new_lbl("f")
            self.file_label[stem] = fl
            self.map[(stem, "")] = fl
            lines = path.read_text(encoding="utf-8").splitlines()
            in_code = False
            seen_std: collections.Counter[str] = collections.Counter()
            seen_ext: collections.Counter[str] = collections.Counter()
            for lineno, ln in enumerate(lines, 1):
                if re.match(r"^`{3,}", ln.strip()):
                    in_code = not in_code
                    continue
                if in_code:
                    continue
                for sm in re.finditer(r'<span\s+id="([^"]+)">\s*</span>', ln):
                    sid = sm.group(1)
                    lbl = f"ref:{re.sub(r'[^A-Za-z0-9_-]', '-', sid)}"
                    self.span_labels[(stem, sid)] = lbl
                    self.map[(stem, sid)] = lbl
                    self.map[(stem, sid.lower())] = lbl
                hm = re.match(r"^(#{2,6})\s+(.*)$", ln)
                if hm:
                    pt = heading_plain_text(hm.group(2))
                    lbl = self._new_lbl("s")
                    self.heading_labels[(stem, lineno)] = lbl

                    s_std = vp_slugify(pt, extended=False)
                    c1 = seen_std[s_std]
                    seen_std[s_std] += 1
                    k1 = f"{s_std}-{c1}" if c1 else s_std
                    self.map.setdefault((stem, k1), lbl)

                    s_ext = vp_slugify(pt, extended=True)
                    c2 = seen_ext[s_ext]
                    seen_ext[s_ext] += 1
                    k2 = f"{s_ext}-{c2}" if c2 else s_ext
                    self.map.setdefault((stem, k2), lbl)

    def resolve(self, cur_stem: str, url: str) -> tuple[str | None, str]:
        """解析内部链接。返回 (label_or_None, kind: 'internal'|'external_doc'|'web')."""
        if url.startswith(("http://", "https://", "mailto:")):
            return None, "web"
        if url.startswith("#"):
            frag = url[1:]
            lbl = self._lookup(cur_stem, frag)
            return lbl, "internal"
        m = re.match(r"^/教程/ModernC/([^#?]+?)(?:\.md)?(?:#(.+))?$", url)
        if m:
            target = m.group(1)
            frag = m.group(2) or ""
            if target == "目录":
                return "mc:toc", "internal"
            lbl = self._lookup(target, frag)
            return lbl, "internal"
        if url.startswith("/"):
            return None, "external_doc"
        # 相对 md 链接
        m2 = re.match(r"^(?:\./)?([^#?]+?)(?:\.md)?(?:#(.+))?$", url)
        if m2 and m2.group(1) in self.file_label:
            return self._lookup(m2.group(1), m2.group(2) or ""), "internal"
        return None, "external_doc"

    def _lookup(self, stem: str, frag: str) -> str | None:
        from urllib.parse import unquote
        f = unquote(frag).strip()
        for cand in (f, f.lower(), vp_slugify(f, False), vp_slugify(f, True)):
            if (stem, cand) in self.map:
                return self.map[(stem, cand)]
        # 回退：去掉标点差异精确比对
        f_norm = re.sub(r"[^0-9a-z\u4e00-\u9fff]+", "", f.lower())
        if f_norm:
            for (st, k), lbl in self.map.items():
                if st == stem and re.sub(r"[^0-9a-z\u4e00-\u9fff]+", "", k.lower()) == f_norm:
                    return lbl
        return self.file_label.get(stem) if not f else None


# ---------- Markdown 表格解析工具 ----------
def split_pipe_row(line: str) -> list[str]:
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|") and not s.endswith(r"\|"):
        s = s[:-1]
    cells: list[str] = []
    buf: list[str] = []
    i = 0
    n = len(s)
    in_code_ticks = 0
    in_math = False
    while i < n:
        ch = s[i]
        if ch == "\\" and i + 1 < n and s[i + 1] == "|":
            buf.append("|")
            i += 2
            continue
        if ch == "\\" and i + 1 < n and in_code_ticks == 0:
            buf.append(ch)
            buf.append(s[i + 1])
            i += 2
            continue
        if ch == "`":
            j = i
            while j < n and s[j] == "`":
                j += 1
            ticks = j - i
            if in_code_ticks == 0:
                in_code_ticks = ticks
            elif in_code_ticks == ticks:
                in_code_ticks = 0
            buf.append(s[i:j])
            i = j
            continue
        if ch == "$" and in_code_ticks == 0:
            in_math = not in_math
            buf.append(ch)
            i += 1
            continue
        if ch == "|" and in_code_ticks == 0 and not in_math:
            cells.append("".join(buf).strip())
            buf = []
            i += 1
            continue
        buf.append(ch)
        i += 1
    cells.append("".join(buf).strip())
    return cells


def is_table_sep(line: str) -> list[str] | None:
    s = line.strip()
    if "|" not in s:
        return None
    parts = split_pipe_row(s)
    if not parts:
        return None
    aligns: list[str] = []
    for p in parts:
        p = p.strip()
        if not re.match(r"^:?-{2,}:?$", p):
            return None
        if p.startswith(":") and p.endswith(":"):
            aligns.append("c")
        elif p.endswith(":"):
            aligns.append("r")
        else:
            aligns.append("l")
    return aligns


def visual_len(cell: str) -> float:
    s = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", cell)
    s = re.sub(r"[`*~]", "", s)
    s = re.sub(r"\[\^[^\]]+\]", "", s)
    s = re.sub(r"\$([^$]+)\$", r"\1", s)
    total = 0.0
    for ch in s:
        cp = ord(ch)
        if cp >= 0x2E80:
            total += 1.75
        else:
            total += 0.92
    return max(total, 2.0)


# ---------- 单章 Markdown -> LaTeX 转换器 ----------
@dataclass
class BuildStats:
    internal_links: int = 0
    unresolved_links: list[tuple[str, str]] = None
    external_doc_links: int = 0
    web_links: int = 0
    figures: int = 0
    tables: int = 0
    code_blocks: int = 0
    footnotes: int = 0

    def __post_init__(self) -> None:
        if self.unresolved_links is None:
            self.unresolved_links = []


class ChapterConverter:
    def __init__(
        self,
        stem: str,
        kind: str,
        meta: dict,
        reg: AnchorRegistry,
        stats: BuildStats,
        aux_pages: dict[str, str] | None = None,
    ) -> None:
        self.stem = stem
        self.kind = kind
        self.meta = meta
        self.reg = reg
        self.stats = stats
        self.aux_pages = aux_pages or {}
        self.raw_lines = (MC_DIR / f"{stem}.md").read_text(encoding="utf-8").splitlines()
        self.footnotes: dict[str, str] = {}
        self.deferred_footnotes: list[str] = []
        self.box_depth = 0
        self.in_listing = False
        self.in_table = False
        self.used_footnotes: set[str] = set()
        self._extract_footnotes()

    def _extract_footnotes(self) -> None:
        """抽取章内全部 [^id]: 定义（支持多行缩进续行），并从正文行列表中置空保留原始行号。"""
        in_code = False
        i = 0
        n = len(self.raw_lines)
        cleaned = list(self.raw_lines)
        while i < n:
            ln = cleaned[i]
            if re.match(r"^`{3,}", ln.strip()):
                in_code = not in_code
                i += 1
                continue
            if not in_code:
                m = re.match(r"^\[\^([^\]]+)\]:\s*(.*)$", ln)
                if m:
                    fid = m.group(1)
                    body_parts = [m.group(2).rstrip()]
                    cleaned[i] = ""
                    j = i + 1
                    while j < n:
                        nxt = cleaned[j]
                        if nxt.startswith(("    ", "\t")) and nxt.strip():
                            body_parts.append(nxt.strip())
                            cleaned[j] = ""
                            j += 1
                        elif nxt == "" and j + 1 < n and cleaned[j + 1].startswith(("    ", "\t")):
                            body_parts.append("")
                            cleaned[j] = ""
                            j += 1
                        else:
                            break
                    self.footnotes[fid] = " ".join(p for p in body_parts if p).strip()
                    i = j
                    continue
            i += 1
        self.lines = cleaned

    def flush_deferred_footnotes(self) -> str:
        if not self.deferred_footnotes or self.box_depth > 0 or self.in_table:
            return ""
        items = self.deferred_footnotes[:]
        self.deferred_footnotes.clear()
        out: list[str] = []
        k = len(items)
        if k > 1:
            out.append(rf"\addtocounter{{footnote}}{{-{k - 1}}}")
        for idx, fn_tex in enumerate(items):
            if idx > 0:
                out.append(r"\stepcounter{footnote}")
            out.append(rf"\footnotetext{{{fn_tex}}}")
        return "\n".join(out) + "\n"

    def render_inline(self, text: str, *, plain_code: bool = False, in_footnote: bool = False) -> str:
        """将行内 Markdown 转为安全的 XeLaTeX。"""
        out: list[str] = []
        i = 0
        n = len(text)
        while i < n:
            # 1) HTML span 锚点
            if text.startswith("<span ", i):
                ms = re.match(r'<span\s+id="([^"]+)">\s*</span>', text[i:])
                if ms:
                    sid = ms.group(1)
                    lbl = self.reg.span_labels.get((self.stem, sid))
                    if lbl:
                        out.append(rf"\phantomsection\label{{{lbl}}}")
                    i += len(ms.group(0))
                    continue

            # 2) HTML 注释
            if text.startswith("<!--", i):
                end = text.find("-->", i + 4)
                if end != -1:
                    i = end + 3
                    continue

            # 3) 行内代码 `...` / ``...``
            if text[i] == "`":
                j = i
                while j < n and text[j] == "`":
                    j += 1
                ticks = j - i
                delim = "`" * ticks
                end = text.find(delim, j)
                if end != -1:
                    code_raw = text[j:end]
                    if len(code_raw) >= 2 and code_raw.startswith(" ") and code_raw.endswith(" ") and code_raw.strip():
                        code_raw = code_raw[1:-1]
                    esc_c = esc_tex_code(code_raw)
                    if plain_code:
                        out.append(rf"\mctt{{{esc_c}}}")
                    else:
                        out.append(rf"\mcinline{{{esc_c}}}")
                    i = end + ticks
                    continue

            # 4) 行内数学 $...$ (排除 $$ 和转义 \$)
            if text[i] == "$" and not text.startswith("$$", i):
                # 寻找闭合的未转义 $
                j = i + 1
                found = -1
                while j < n:
                    if text[j] == "\\":
                        j += 2
                        continue
                    if text[j] == "$":
                        found = j
                        break
                    j += 1
                if found != -1 and found > i + 1:
                    inner = text[i + 1:found]
                    # 避免把 "$100 ... $200" 误判为数学（ModernC 中几乎无美元符，仅以首尾非空白简单守卫）
                    if not (inner.startswith(" ") and inner.endswith(" ")):
                        out.append(f"${clean_math(inner)}$")
                        i = found + 1
                        continue

            # 5) 反斜杠转义 Markdown 标点
            if text[i] == "\\" and i + 1 < n and text[i + 1] in r"\`*_{}[]()#+-.!|<>~":
                out.append(esc_tex(text[i + 1]))
                i += 2
                continue

            # 6) 脚注引用 [^id]
            if text.startswith("[^", i) and not in_footnote:
                mf = re.match(r"\[\^([^\]]+)\]", text[i:])
                if mf and mf.group(1) in self.footnotes:
                    fid = mf.group(1)
                    self.stats.footnotes += 1
                    fn_tex = self.render_inline(self.footnotes[fid], plain_code=True, in_footnote=True)
                    if self.box_depth > 0 or self.in_table:
                        out.append(r"\footnotemark{}")
                        self.deferred_footnotes.append(fn_tex)
                    else:
                        out.append(rf"\footnote{{{fn_tex}}}")
                    i += len(mf.group(0))
                    continue

            # 7) 链接 [label](url)（支持 label 内含转义 \[ \] 与行内代码）
            if text[i] == "[":
                parsed = self._parse_link(text, i)
                if parsed is not None:
                    lbl_md, url, end_idx = parsed
                    lbl_tex = self.render_inline(lbl_md, plain_code=True, in_footnote=in_footnote)
                    target_lbl, lkind = self.reg.resolve(self.stem, url)
                    if lkind == "web":
                        self.stats.web_links += 1
                        out.append(rf"\href{{{esc_url(url)}}}{{{lbl_tex}}}")
                    elif lkind == "internal":
                        self.stats.internal_links += 1
                        if target_lbl:
                            out.append(rf"\hyperref[{target_lbl}]{{{lbl_tex}}}")
                        else:
                            self.stats.unresolved_links.append((self.stem, url))
                            out.append(lbl_tex)
                    else:
                        self.stats.external_doc_links += 1
                        out.append(lbl_tex)
                    i = end_idx
                    continue

            # 8) 删除线 ~~...~~
            if text.startswith("~~", i):
                end = text.find("~~", i + 2)
                if end != -1 and end > i + 2:
                    inner = self.render_inline(text[i + 2:end], plain_code=True, in_footnote=in_footnote)
                    out.append(rf"\sout{{{inner}}}")
                    i = end + 2
                    continue

            # 9) 粗斜体 ***...***
            if text.startswith("***", i):
                end = self._find_emph_close(text, i + 3, "***")
                if end != -1:
                    inner = self.render_inline(text[i + 3:end], plain_code=plain_code, in_footnote=in_footnote)
                    out.append(rf"\textbf{{\textit{{{inner}}}}}")
                    i = end + 3
                    continue

            # 10) 粗体 **...**
            if text.startswith("**", i):
                end = self._find_emph_close(text, i + 2, "**")
                if end != -1:
                    inner = self.render_inline(text[i + 2:end], plain_code=plain_code, in_footnote=in_footnote)
                    out.append(rf"\textbf{{{inner}}}")
                    i = end + 2
                    continue

            # 11) 斜体 *...*
            if text[i] == "*" and i + 1 < n and text[i + 1] not in (" ", "*"):
                end = self._find_emph_close(text, i + 1, "*")
                if end != -1 and text[end - 1] != " ":
                    inner = self.render_inline(text[i + 1:end], plain_code=plain_code, in_footnote=in_footnote)
                    out.append(rf"\textit{{{inner}}}")
                    i = end + 1
                    continue

            # 12) 下划线斜体 _..._（仅在词边界触发，避免命中 C 标识符）
            if text[i] == "_" and (i == 0 or not re.match(r"[A-Za-z0-9_]", text[i - 1])):
                if i + 1 < n and text[i + 1] not in (" ", "_"):
                    end = self._find_underscore_close(text, i + 1)
                    if end != -1:
                        inner = self.render_inline(text[i + 1:end], plain_code=plain_code, in_footnote=in_footnote)
                        out.append(rf"\textit{{{inner}}}")
                        i = end + 1
                        continue

            # 13) 硬换行（行尾双空格）
            if text[i] == "\n":
                out.append(" ")
                i += 1
                continue

            out.append(esc_tex(text[i]))
            i += 1
        return "".join(out)

    @staticmethod
    def _parse_link(text: str, start: int) -> tuple[str, str, int] | None:
        n = len(text)
        i = start + 1
        depth = 1
        in_ticks = 0
        while i < n and depth > 0:
            ch = text[i]
            if ch == "\\" and in_ticks == 0 and i + 1 < n:
                i += 2
                continue
            if ch == "`":
                j = i
                while j < n and text[j] == "`":
                    j += 1
                t = j - i
                in_ticks = 0 if in_ticks == t else (t if in_ticks == 0 else in_ticks)
                i = j
                continue
            if in_ticks == 0:
                if ch == "[":
                    depth += 1
                elif ch == "]":
                    depth -= 1
                    if depth == 0:
                        break
            i += 1
        if depth != 0 or i + 1 >= n or text[i + 1] != "(":
            return None
        lbl_md = text[start + 1:i]
        j = i + 2
        pdepth = 1
        while j < n and pdepth > 0:
            if text[j] == "\\" and j + 1 < n:
                j += 2
                continue
            if text[j] == "(":
                pdepth += 1
            elif text[j] == ")":
                pdepth -= 1
                if pdepth == 0:
                    break
            j += 1
        if pdepth != 0:
            return None
        url = text[i + 2:j].strip()
        if not url or " " in url:
            return None
        return lbl_md, url, j + 1

    @staticmethod
    def _find_emph_close(text: str, start: int, delim: str) -> int:
        n = len(text)
        dlen = len(delim)
        i = start
        in_ticks = 0
        in_math = False
        while i <= n - dlen:
            ch = text[i]
            if ch == "\\" and in_ticks == 0 and i + 1 < n:
                i += 2
                continue
            if ch == "`":
                j = i
                while j < n and text[j] == "`":
                    j += 1
                t = j - i
                in_ticks = 0 if in_ticks == t else (t if in_ticks == 0 else in_ticks)
                i = j
                continue
            if ch == "$" and in_ticks == 0:
                in_math = not in_math
                i += 1
                continue
            if in_ticks == 0 and not in_math and text.startswith(delim, i):
                # 对单 * 确保不是 ** 开头
                if dlen == 1 and i + 1 < n and text[i + 1] == "*":
                    i += 2
                    continue
                if i > start:
                    return i
            i += 1
        return -1

    @staticmethod
    def _find_underscore_close(text: str, start: int) -> int:
        n = len(text)
        i = start
        in_ticks = 0
        while i < n:
            ch = text[i]
            if ch == "\\" and in_ticks == 0 and i + 1 < n:
                i += 2
                continue
            if ch == "`":
                in_ticks = 0 if in_ticks else 1
                i += 1
                continue
            if in_ticks == 0 and ch == "_" and text[i - 1] != " ":
                if i + 1 == n or not re.match(r"[A-Za-z0-9_]", text[i + 1]):
                    return i
            i += 1
        return -1

    def convert(self) -> str:
        if self.kind == "index":
            return self._convert_index()
        if self.kind == "takeaways":
            return self._convert_takeaways()
        if self.kind == "bib":
            return self._convert_bib()
        return self._convert_standard()

    def _emit_chapter_header(self, first_h1: str) -> str:
        fl = self.reg.file_label[self.stem]
        if self.kind == "level":
            m = self.meta
            return rf"\mclevelbanner{{{m['num']}}}{{{m['zh']}}}{{{m['en']}}}{{{fl}}}" + "\n"
        if self.kind == "chapter":
            num = self.meta["num"]
            ttl = re.sub(r"^第\s*\d+\s*章[：:\s]*", "", first_h1).strip()
            return rf"\mcchapter{{{num}}}{{{self.render_inline(ttl, plain_code=True)}}}{{{fl}}}" + "\n"
        tag = self.meta["tag"]
        ttl = self.meta.get("title", first_h1)
        return rf"\mcstarchapter{{{tag}}}{{{self.render_inline(ttl, plain_code=True)}}}{{{fl}}}" + "\n"

    def _convert_standard(self) -> str:
        out: list[str] = []
        lines = self.lines
        n = len(lines)
        i = 0
        h1_done = False
        box_stack: list[str] = []

        while i < n:
            ln = lines[i]
            stripped = ln.strip()

            # 空行或 [[toc]] 或纯 HTML 注释
            if not stripped or stripped == "[[toc]]" or re.match(r"^<!--[\s\S]*-->$", stripped):
                i += 1
                continue

            # 一级标题（章/篇首）
            if not h1_done and stripped.startswith("# "):
                out.append(self._emit_chapter_header(stripped[2:].strip()))
                h1_done = True
                i += 1
                continue

            # PDF 已有独立版权页（cover.tex），跳过前言中重复的“书目信息”（保留网页版 前言.md 原文）
            if self.kind == "front" and stripped == "## 书目信息":
                i += 1
                while i < n and not re.match(r"^##\s+", lines[i].strip()):
                    i += 1
                continue

            # 水平分隔线
            if re.match(r"^(?:---+|\*\*\*+)$", stripped):
                out.append(r"\par\vspace{6pt}{\noindent\color{RuleLight}\hrule height 0.4pt}\par\vspace{6pt}" + "\n")
                i += 1
                continue

            # 容器关闭 :::
            if re.match(r"^:::\s*$", stripped) and box_stack:
                env = box_stack.pop()
                if env != "code-group":
                    out.append(rf"\end{{{env}}}" + "\n")
                    self.box_depth = max(0, self.box_depth - 1)
                    if env == "mclistingbox":
                        self.in_listing = False
                    out.append(self.flush_deferred_footnotes())
                i += 1
                continue

            # 容器开启 ::: type [title]
            mc = re.match(r"^:::\s*([a-zA-Z0-9_-]+)(?:\s+(.*))?$", stripped)
            if mc:
                ctype = mc.group(1).lower()
                ctitle_raw = (mc.group(2) or "").strip()
                if ctype == "code-group":
                    box_stack.append("code-group")
                    i += 1
                    continue
                ctitle = self.render_inline(ctitle_raw, plain_code=True) if ctitle_raw else ""
                if ctype == "info" and ctitle_raw == "本章内容":
                    env, opt = "mcoverviewbox", "本章内容"
                elif ctype == "info" and ctitle_raw == "本级吉祥物":
                    env, opt = "mcmascotbox", "本级吉祥物"
                elif ctype == "info":
                    env, opt = "mcinfobox", (ctitle or "说明")
                elif ctype == "tip":
                    env, opt = "mctakeawaybox", (ctitle or "要点")
                elif ctype == "warning":
                    env = "mcwarninner" if self.box_depth > 0 else "mcwarnbox"
                    opt = ctitle or "注意"
                elif ctype == "details":
                    if ctitle_raw.startswith("清单"):
                        env, opt = "mclistingbox", ctitle
                    else:
                        env, opt = "mcdetailsbox", (ctitle or "练习 / 说明")
                else:
                    env, opt = "mcinfobox", (ctitle or ctype)
                out.append(rf"\begin{{{env}}}[{{{opt}}}]" + "\n")
                box_stack.append(env)
                self.box_depth += 1
                if env == "mclistingbox":
                    self.in_listing = True
                i += 1
                continue

            # 二~四级标题
            hm = re.match(r"^(#{2,5})\s+(.*)$", stripped)
            if hm:
                level = len(hm.group(1))
                htext_raw = hm.group(2).strip()
                htex = self.render_inline(htext_raw, plain_code=True)
                lbl = self.reg.heading_labels.get((self.stem, i + 1), "")
                if level == 2:
                    # 使用 \texorpdfstring 防止宏污染 PDF 书签
                    pdf_s = esc_pdf_str(htext_raw)
                    out.append(rf"\mcsec{{\texorpdfstring{{{htex}}}{{{pdf_s}}}}}{{{lbl}}}" + "\n")
                elif level == 3:
                    out.append(rf"\mcsubsec{{{htex}}}{{{lbl}}}" + "\n")
                else:
                    out.append(rf"\mcsubsubsec{{{htex}}}{{{lbl}}}" + "\n")
                i += 1
                continue

            # 独立代码块 ```...
            mf = re.match(r"^(`{3,})(.*)$", stripped)
            if mf:
                fence = mf.group(1)
                info = mf.group(2).strip()
                code_lines: list[str] = []
                i += 1
                while i < n and not lines[i].strip().startswith(fence):
                    code_lines.append(lines[i])
                    i += 1
                if i < n:
                    i += 1
                out.append(self._render_code_block(info, code_lines))
                continue

            # 块级数学 $$...$$
            if stripped.startswith("$$"):
                if stripped.endswith("$$") and len(stripped) > 4:
                    math_body = stripped[2:-2].strip()
                    i += 1
                else:
                    mb: list[str] = []
                    rest = stripped[2:].strip()
                    if rest:
                        mb.append(rest)
                    i += 1
                    while i < n:
                        s2 = lines[i].strip()
                        if s2.endswith("$$"):
                            before = s2[:-2].strip()
                            if before:
                                mb.append(before)
                            i += 1
                            break
                        mb.append(lines[i])
                        i += 1
                    math_body = "\n".join(mb).strip()
                math_body = clean_math(math_body)
                # 去掉公式前段落末尾的多余空行，避免 LaTeX 插入空段落导致上边距过大
                if out and out[-1].endswith("\n\n"):
                    out[-1] = out[-1][:-1]
                if re.match(r"^\\begin\{(align|equation|gather|multline)\*?\}", math_body):
                    out.append(math_body + "\n")
                else:
                    out.append("\\[\n" + math_body + "\n\\]\n")
                continue

            # 独立图片 ![alt](/images/ModernC/fig_XX_Y.svg) + 紧随的 **图 X.Y ...**
            mi = re.match(r"^!\[(.*)\]\(([^)\s]+)\)$", stripped)
            if mi:
                alt, img_url = mi.group(1), mi.group(2)
                cap_md = ""
                j = i + 1
                while j < n and not lines[j].strip():
                    j += 1
                if j < n and re.match(r"^\*\*图\s+\d+\.\d+.*\*\*$", lines[j].strip()):
                    cap_md = lines[j].strip()[2:-2].strip()
                    i = j + 1
                else:
                    i += 1
                out.append(self._render_figure(img_url, cap_md, alt))
                continue

            # 表格（当前行含 | 且下一行为分隔行）
            if "|" in stripped and i + 1 < n and is_table_sep(lines[i + 1]) is not None:
                aligns = is_table_sep(lines[i + 1])
                hdr = split_pipe_row(lines[i])
                rows: list[list[str]] = []
                i += 2
                while i < n and lines[i].strip() and "|" in lines[i]:
                    if lines[i].strip().startswith(":::") or lines[i].strip().startswith("```"):
                        break
                    rows.append(split_pipe_row(lines[i]))
                    i += 1
                out.append(self._render_table(hdr, aligns, rows))
                out.append(self.flush_deferred_footnotes())
                continue

            # 表题（整行粗体或 **表 X.Y ...** 后跟说明）与紧随其后的表格捆绑，杜绝孤立表题
            if re.match(r"^\*\*表\s+[\dA-Za-z]+\.\d+", stripped):
                j = i + 1
                while j < n and not lines[j].strip():
                    j += 1
                if j + 1 < n and "|" in lines[j] and is_table_sep(lines[j + 1]) is not None:
                    aligns = is_table_sep(lines[j + 1])
                    hdr = split_pipe_row(lines[j])
                    rows = []
                    k = j + 2
                    while k < n and lines[k].strip() and "|" in lines[k]:
                        if lines[k].strip().startswith(":::") or lines[k].strip().startswith("```"):
                            break
                        rows.append(split_pipe_row(lines[k]))
                        k += 1
                    out.append(self._render_table(hdr, aligns, rows, caption_md=stripped))
                    out.append(self.flush_deferred_footnotes())
                    i = k
                    continue

            # 独立清单粗体标题行（附着于下方代码块，防止孤行）
            if re.match(r"^\*\*(?:表|清单)\s+[\dA-Za-z]+\.\d+.*\*\*$", stripped):
                cap_inner = stripped[2:-2].strip()
                out.append(rf"\mctabcaption{{{self.render_inline(cap_inner, plain_code=True)}}}" + "\n")
                i += 1
                continue

            # 无序 / 有序列表
            if re.match(r"^(\s*)(?:[-*+]\s+|\d+\.\s+)", ln):
                lst_tex, i = self._parse_list(i)
                out.append(lst_tex)
                continue

            # 普通段落（合并连续非特殊行）
            para_lines: list[str] = []
            while i < n:
                cur = lines[i]
                cs = cur.strip()
                if (
                    not cs
                    or cs == "[[toc]]"
                    or cs.startswith(("#", "```", "$$", ":::"))
                    or re.match(r"^(?:---+|\*\*\*+)$", cs)
                    or re.match(r"^!\[.*\]\([^)\s]+\)$", cs)
                    or re.match(r"^\s*(?:[-*+]\s+|\d+\.\s+)", cur)
                    or ("|" in cs and i + 1 < n and is_table_sep(lines[i + 1]) is not None)
                ):
                    break
                # 保留 Markdown 行尾双空格硬换行
                if cur.endswith("  "):
                    para_lines.append(cur.rstrip() + "\x03BR\x03")
                else:
                    para_lines.append(cs)
                i += 1
            if para_lines:
                joined = self._join_cjk_lines(para_lines)
                if "\x03BR\x03" in joined:
                    segs = [self.render_inline(p.strip()) for p in joined.split("\x03BR\x03") if p.strip()]
                    out.append("\\\\\n".join(segs) + "\n\n")
                else:
                    out.append(self.render_inline(joined) + "\n\n")

        # 兜底关闭未闭合容器
        while box_stack:
            env = box_stack.pop()
            if env != "code-group":
                out.append(rf"\end{{{env}}}" + "\n")
                self.box_depth = max(0, self.box_depth - 1)
        out.append(self.flush_deferred_footnotes())
        return "".join(out)

    @staticmethod
    def _join_cjk_lines(parts: list[str]) -> str:
        res = parts[0]
        for nxt in parts[1:]:
            if res.endswith("\x03BR\x03"):
                res += nxt
            elif ord(res[-1]) >= 0x2E80 and ord(nxt[0]) >= 0x2E80:
                res += nxt
            else:
                res += " " + nxt
        return res

    def _parse_list(self, start: int) -> tuple[str, int]:
        """递归解析缩进嵌套的 Markdown 列表。"""
        lines = self.lines
        n = len(lines)
        m0 = re.match(r"^(\s*)(?:([-*+])|(\d+)\.)\s+(.*)$", lines[start])
        assert m0
        base_indent = len(m0.group(1).replace("\t", "    "))
        ordered = m0.group(3) is not None
        start_num = int(m0.group(3)) if ordered else 1
        env = "enumerate" if ordered else "itemize"
        opt = f"[start={start_num}]" if (ordered and start_num != 1) else ""
        out = [rf"\begin{{{env}}}{opt}" + "\n"]

        i = start
        while i < n:
            ln = lines[i]
            if not ln.strip():
                # 窥探空行后是否仍是同级或更深列表项
                j = i + 1
                while j < n and not lines[j].strip():
                    j += 1
                if j < n:
                    mj = re.match(r"^(\s*)(?:([-*+])|(\d+)\.)\s+", lines[j])
                    if mj and len(mj.group(1).replace("\t", "    ")) >= base_indent:
                        ind_j = len(mj.group(1).replace("\t", "    "))
                        ord_j = mj.group(3) is not None
                        if ind_j > base_indent or ord_j == ordered:
                            i = j
                            continue
                break

            m = re.match(r"^(\s*)(?:([-*+])|(\d+)\.)\s+(.*)$", ln)
            if not m:
                break
            ind = len(m.group(1).replace("\t", "    "))
            is_ord = m.group(3) is not None
            if ind < base_indent or (ind == base_indent and is_ord != ordered):
                break
            if ind > base_indent:
                sub_tex, i = self._parse_list(i)
                out.append(sub_tex)
                continue

            item_lines = [m.group(4).strip()]
            i += 1
            sub_blocks: list[str] = []
            while i < n:
                nxt = lines[i]
                ns = nxt.strip()
                if not ns:
                    j = i + 1
                    while j < n and not lines[j].strip():
                        j += 1
                    if j < n:
                        nind = len(lines[j]) - len(lines[j].lstrip(" "))
                        if nind >= base_indent + 2 and (lines[j].strip().startswith("```") or re.match(r"^\s*(?:[-*+]\s+|\d+\.\s+)", lines[j])):
                            i = j
                            continue
                    break
                if ns.startswith((":::", "#")):
                    break
                mn = re.match(r"^(\s*)(?:([-*+])|(\d+)\.)\s+", nxt)
                if mn:
                    nind = len(mn.group(1).replace("\t", "    "))
                    if nind > base_indent:
                        st, i = self._parse_list(i)
                        sub_blocks.append(st)
                        continue
                    break
                # 列表项内的缩进代码块
                if ns.startswith("```"):
                    nind = len(nxt) - len(nxt.lstrip(" "))
                    if nind >= base_indent + 2:
                        mf = re.match(r"^(`{3,})(.*)$", ns)
                        assert mf
                        fence, info = mf.group(1), mf.group(2).strip()
                        cl: list[str] = []
                        i += 1
                        while i < n and not lines[i].strip().startswith(fence):
                            cl.append(lines[i][min(nind, len(lines[i])):] if lines[i].startswith(" " * nind) else lines[i])
                            i += 1
                        if i < n:
                            i += 1
                        sub_blocks.append(self._render_code_block(info, cl))
                        continue
                    break
                nind = len(nxt) - len(nxt.lstrip(" "))
                if nind >= base_indent + 2:
                    item_lines.append(ns)
                    i += 1
                else:
                    break

            item_tex = self.render_inline(self._join_cjk_lines(item_lines))
            out.append(rf"  \item {item_tex}" + "\n")
            for sb in sub_blocks:
                out.append(sb)

        out.append(rf"\end{{{env}}}" + "\n")
        return "".join(out), i

    def _render_code_block(self, info: str, code_lines: list[str]) -> str:
        self.stats.code_blocks += 1
        # 解析类似: c:line-numbers=12 [heron.c]
        tab_title = ""
        mt = re.search(r"\[([^\]]+)\]", info)
        if mt:
            tab_title = mt.group(1).strip()
            info_wo_tab = (info[:mt.start()] + info[mt.end():]).strip()
        else:
            info_wo_tab = info
        line_nums = False
        first_num = 1
        mln = re.search(r":line-numbers(?:=(\d+))?", info_wo_tab)
        if mln:
            line_nums = True
            if mln.group(1):
                first_num = int(mln.group(1))
            lang = info_wo_tab[:mln.start()].strip().lower()
        else:
            lang = info_wo_tab.split()[0].lower() if info_wo_tab else ""

        if lang in ("c", "h", "cpp"):
            body = highlight_c_lines(code_lines)
            env = "mccodebare" if self.in_listing else "mccode"
        elif lang in ("asm", "s", "assembly"):
            body = highlight_asm_lines(code_lines)
            env = "mccodebare" if self.in_listing else "mccode"
        elif lang in ("console", "ansi", "sh", "bash", "shell"):
            body = [esc_verb(ANSI_ESC_RE.sub("", l)) for l in code_lines]
            env = "mccodebare" if self.in_listing else "mcout"
        else:
            body = [esc_verb(ANSI_ESC_RE.sub("", l)) for l in code_lines]
            env = "mccodebare" if self.in_listing else ("mcout" if tab_title == "终端" else "mccode")

        opts: list[str] = []
        if line_nums:
            margin_l = "18pt" if self.in_listing else "22pt"
            opts.extend(["numbers=left", f"firstnumber={first_num}", "numbersep=6pt", f"xleftmargin={margin_l}"])
        # 版心 16.5cm + Inconsolata：>90 字符时略缩小字号减少折行
        max_len = max((len(l) for l in code_lines), default=0)
        if max_len > 90:
            opts.append(r"fontsize=\scriptsize")
        opt_str = f"[{', '.join(opts)}]" if opts else ""

        parts: list[str] = []
        if tab_title:
            parts.append(rf"\mccodetab{{{esc_tex(tab_title)}}}" + "\n")
        parts.append(rf"\begin{{{env}}}{opt_str}" + "\n")
        parts.extend(line + "\n" for line in body)
        parts.append(rf"\end{{{env}}}" + "\n")
        return "".join(parts)

    def _render_figure(self, img_url: str, cap_md: str, alt: str) -> str:
        self.stats.figures += 1
        fig_stem = pathlib.Path(img_url).stem
        pdf_path = FIGS_PDF_DIR / f"{fig_stem}.pdf"
        if not pdf_path.exists():
            return rf"\par\textbf{{[缺少矢量图：{esc_tex(fig_stem)}.pdf]}}\par" + "\n"
        # 未编号行内内存/指针示意图（fig_XX_a..z）保持自然紧凑比例
        is_inline_ptr = bool(re.match(r"^fig_\d+_[a-z]$", fig_stem))
        max_h = "0.26\\textheight" if is_inline_ptr else "0.72\\textheight"
        max_w = "0.92\\linewidth" if is_inline_ptr else "0.96\\linewidth"
        # 使用相对路径 figs/fig_XX_Y.pdf（cwd 为 BUILD_DIR）
        out = [
            "\n\\par\\vspace{7pt}\n",
            "\\noindent\\begin{minipage}{\\linewidth}\n",
            "  \\centering\n",
            f"  \\includegraphics[max width={max_w}, max height={max_h}, keepaspectratio]{{figs/{fig_stem}.pdf}}\n",
        ]
        if cap_md:
            cap_tex = self.render_inline(cap_md, plain_code=True)
            out.append(f"  \\mcfigcaption{{{cap_tex}}}\n")
        out.append("\\end{minipage}\\par\\vspace{7pt}\n\n")
        return "".join(out)

    def _render_table(
        self,
        hdr: list[str],
        aligns: list[str],
        rows: list[list[str]],
        caption_md: str = "",
    ) -> str:
        self.stats.tables += 1
        ncols = max(len(hdr), len(aligns), *(len(r) for r in rows)) if rows else max(len(hdr), len(aligns))
        aligns = (aligns + ["l"] * ncols)[:ncols]
        hdr = (hdr + [""] * ncols)[:ncols]
        rows = [(r + [""] * ncols)[:ncols] for r in rows]

        # 计算各列视觉宽度（第 95 百分位，避免偶发长单元格过度挤压短列）
        col_w: list[float] = []
        for c in range(ncols):
            vals = sorted([visual_len(hdr[c])] + [visual_len(r[c]) for r in rows])
            w_max = vals[-1]
            w_p85 = vals[int(0.85 * (len(vals) - 1))]
            col_w.append(max(3.0, 0.55 * w_max + 0.45 * w_p85))
        total_w = sum(col_w)

        self.in_table = True
        hdr_tex = " & ".join(rf"\textbf{{\sffamily {self.render_inline(c, plain_code=True)}}}" for c in hdr)
        body_tex_rows = [
            " & ".join(self.render_inline(c, plain_code=True) for c in r)
            for r in rows
        ]
        self.in_table = False

        # 判断排版模式：超长表 (>28 行) 用 longtable（配 \needspace 防页底分页死循环）；其余整表用纯黑白 booktabs 三线表
        use_long = len(rows) > 28 and self.box_depth == 0
        # A4 左右边距 2.25cm -> 版心 16.5cm ≈ 467.7pt
        tabcolsep_pt = 3.0 if ncols >= 7 else 4.8
        usable_pt = 462.0 - 2.0 * ncols * tabcolsep_pt
        if self.box_depth > 0:
            usable_pt -= 22.0

        use_spread = not use_long and total_w <= 60.0 and ncols <= 7

        def make_colspec() -> str:
            if not use_long and ncols >= 8:
                return "@{}" + "".join(aligns) + "@{}"
            if use_spread:
                return r"@{\extracolsep{\fill}}" + "".join(aligns) + "@{}"
            min_w = 22.0 if ncols >= 6 else 30.0
            raw = [max(min_w, usable_pt * (w / total_w)) for w in col_w]
            scale = usable_pt / sum(raw)
            widths = [w * scale for w in raw]
            amap = {"l": "L", "c": "C", "r": "R"}
            return "@{}" + "".join(f"{amap[a]}{{{w:.1f}pt}}" for a, w in zip(aligns, widths)) + "@{}"

        colspec = make_colspec()
        fontsize = r"\scriptsize" if ncols >= 7 else r"\footnotesize"

        cap_tex = ""
        if caption_md:
            if re.match(r"^\*\*.*\*\*$", caption_md) and caption_md.count("**") == 2:
                cap_tex = rf"{{\noindent\footnotesize\sffamily\bfseries\color{{InkBlack}}{self.render_inline(caption_md[2:-2].strip(), plain_code=True)}\par}}"
            else:
                cap_tex = rf"{{\noindent\footnotesize\rmfamily\color{{InkDark}}{self.render_inline(caption_md, plain_code=True)}\par}}"

        out = ["\n\\begingroup\n", f"{fontsize}\n", f"\\setlength{{\\tabcolsep}}{{{tabcolsep_pt}pt}}\n"]
        if use_long:
            out.append("\\needspace{12\\baselineskip}\n")
            if cap_tex:
                out.append(f"\\par\\vspace{{8pt}}{cap_tex}\\nopagebreak\\vspace{{3pt}}\\nopagebreak\n")
            out.append(f"\\begin{{longtable}}{{{colspec}}}\n")
            out.append("\\toprule\n")
            out.append(f"{hdr_tex} \\\\\n")
            out.append("\\midrule\n\\endfirsthead\n")
            out.append("\\toprule\n")
            out.append(f"{hdr_tex} \\\\\n")
            out.append("\\midrule\n\\endhead\n")
            out.append("\\midrule\n")
            out.append(f"\\multicolumn{{{ncols}}}{{r}}{{\\scriptsize\\color{{InkLight}}（续下页）}} \\\\\n")
            out.append("\\endfoot\n\\bottomrule\n\\endlastfoot\n")
            for rt in body_tex_rows:
                out.append(f"{rt} \\\\\n")
            out.append("\\end{longtable}\n")
        else:
            out.append("\\par\\vspace{9pt}\\noindent\\begin{minipage}{\\linewidth}\n")
            if cap_tex:
                out.append(f"{cap_tex}\\vspace{{4pt}}\n")
            out.append("\\centering\n")
            if use_spread:
                out.append("\\begin{adjustbox}{max width=\\linewidth}\n")
                out.append(f"\\begin{{tabular*}}{{\\linewidth}}{{{colspec}}}\n")
                out.append("\\toprule\n")
                out.append(f"{hdr_tex} \\\\\n")
                out.append("\\midrule\n")
                for rt in body_tex_rows:
                    out.append(f"{rt} \\\\\n")
                out.append("\\bottomrule\n\\end{tabular*}\n")
                out.append("\\end{adjustbox}\n")
            else:
                out.append("\\begin{adjustbox}{max width=\\linewidth}\n")
                out.append(f"\\begin{{tabular}}{{{colspec}}}\n")
                out.append("\\toprule\n")
                out.append(f"{hdr_tex} \\\\\n")
                out.append("\\midrule\n")
                for rt in body_tex_rows:
                    out.append(f"{rt} \\\\\n")
                out.append("\\bottomrule\n\\end{tabular}\n")
                out.append("\\end{adjustbox}\n")
            out.append("\\end{minipage}\\par\\vspace{9pt}\n")
        out.append("\\endgroup\n\n")
        return "".join(out)

    def _convert_takeaways(self) -> str:
        """要点汇总：紧凑无分割线同行速查表 + 右对齐 PDF 实际页码回跳。"""
        out = [self._emit_chapter_header("要点汇总")]
        out.append(
            "{\\noindent\\footnotesize\\color{InkMuted}本附录汇集全书各章的核心要点，可作速查手册使用。"
            "点击要点编号或右侧页码，可直接跳回正文中对应小节。}\\par\\vspace{0.5em}\n"
        )
        out.append("\\begingroup\\linespread{1.14}\\selectfont\\footnotesize\\setlength{\\parindent}{0pt}\\setlength{\\parskip}{0pt}\n")
        lines = self.lines
        n = len(lines)
        i = 0
        while i < n:
            s = lines[i].strip()
            hm = re.match(r"^##\s+(.*)$", s)
            if hm:
                ht = hm.group(1).strip()
                lbl = self.reg.heading_labels.get((self.stem, i + 1), "")
                htex = self.render_inline(ht, plain_code=True)
                out.append(
                    "\\needspace{3\\baselineskip}\\par\\vspace{0.85em}"
                    f"\\phantomsection\\label{{{lbl}}}"
                    f"{{\\noindent\\small\\sffamily\\bfseries\\color{{InkBlack}}{htex}\\par}}"
                    "\\nopagebreak\\vspace{0.25em}\\nopagebreak\n"
                )
                i += 1
                continue
            mt = re.match(r"^:::\s*tip\s+\[([^\]]+)\]\(([^)]+)\)\s*$", s)
            if mt:
                label_md, url = mt.group(1), mt.group(2)
                body_lines: list[str] = []
                i += 1
                while i < n and lines[i].strip() != ":::":
                    if lines[i].strip():
                        body_lines.append(lines[i].strip())
                    i += 1
                if i < n:
                    i += 1
                tlbl, _ = self.reg.resolve(self.stem, url)
                self.stats.internal_links += 1
                ltex = self.render_inline(label_md, plain_code=True)
                btex = self.render_inline(self._join_cjk_lines(body_lines), plain_code=True)
                if tlbl:
                    head = rf"\hyperref[{tlbl}]{{\sffamily\bfseries\color{{InkBlack}}{ltex}}}"
                    pg = rf"\hyperref[{tlbl}]{{\rmfamily\color{{InkLight}}\pageref*{{{tlbl}}}}}"
                else:
                    self.stats.unresolved_links.append((self.stem, url))
                    head = rf"{{\sffamily\bfseries\color{{InkBlack}}{ltex}}}"
                    pg = ""
                pg_tail = rf"\unskip\nobreak\hfill\penalty50\hskip1em\null\nobreak\hfill\mbox{{{pg}}}" if pg else ""
                out.append(
                    f"\\noindent\\hangindent=1.5em\\hangafter=1 "
                    f"{head}\\hspace{{0.65em}}{{\\color{{InkDark}}{btex}}}{pg_tail}"
                    "\\par\\vspace{1.6pt}\n"
                )
                continue
            i += 1
        out.append("\\endgroup\n")
        return "".join(out)

    def _convert_bib(self) -> str:
        """参考文献：经典学术悬挂缩进条目（无色块符号）+ 精确锚点。"""
        out = [self._emit_chapter_header("参考文献")]
        out.append("\\begingroup\\setlength{\\parindent}{0pt}\\small\n")
        for ln in self.lines:
            s = ln.strip()
            if s.startswith("- "):
                out.append(rf"\noindent\hangindent=1.8em\hangafter=1 {self.render_inline(s[2:].strip())}\par\vspace{{5pt}}" + "\n")
        out.append("\\endgroup\n")
        return "".join(out)

    def _convert_index(self) -> str:
        """索引：经典双栏黑白学术索引，保留子条目缩进、分号多词条，页码自动解析为中文 PDF 实际页码并去重。"""
        out = [self._emit_chapter_header("索引")]
        out.append(
            "{\\noindent\\footnotesize\\color{InkMuted}本索引条目与原书第 3 版保持一致；条目后的数字为本中文 PDF 的实际页码"
            "（同一页内的重复引用已去重），点击页码可跳转至对应章节。}\\par\\vspace{0.6em}\n"
        )
        out.append("\\setlength{\\columnsep}{16pt}\n")
        out.append("\\begingroup\\linespread{1.06}\\selectfont\\setlength{\\parskip}{0pt}\n")
        out.append("\\begin{multicols}{2}\n\\raggedright\\scriptsize\n")
        link_re = re.compile(r"\[([^\]]+)\]\(([^)]+)\)")
        link_run_re = re.compile(r"\[[^\]]+\]\([^)]+\)(?:\s*,\s*\[[^\]]+\]\([^)]+\))*")
        roman_vals = {"i": 1, "v": 5, "x": 10, "l": 50, "c": 100}

        def page_sort_key(lbl: str, orig_pos: int) -> tuple[int, int, int]:
            p = self.aux_pages.get(lbl, "")
            if p.isdigit():
                return (1, int(p), orig_pos)
            pl = p.lower()
            if pl and all(ch in roman_vals for ch in pl):
                total, prev = 0, 0
                for ch in reversed(pl):
                    v = roman_vals[ch]
                    total = total - v if v < prev else total + v
                    prev = v
                return (0, total, orig_pos)
            return (2, orig_pos, orig_pos)

        def render_link_run(run_md: str) -> str:
            seen_lbls: list[str] = []
            seen_keys: set[str] = set()
            for lm in link_re.finditer(run_md):
                url = lm.group(2)
                tlbl, _ = self.reg.resolve(self.stem, url)
                self.stats.internal_links += 1
                if tlbl:
                    # 若已有收敛后的 main.aux 页码，则按实际 PDF 页码去重（避免同页多小节出现 "35, 35"）
                    dkey = f"p:{self.aux_pages[tlbl]}" if tlbl in self.aux_pages else f"l:{tlbl}"
                    if dkey not in seen_keys:
                        seen_keys.add(dkey)
                        seen_lbls.append(tlbl)
                else:
                    self.stats.unresolved_links.append((self.stem, url))
            if self.aux_pages and len(seen_lbls) > 1:
                seen_lbls = [
                    l for _, l in sorted(enumerate(seen_lbls), key=lambda kv: page_sort_key(kv[1], kv[0]))
                ]
            return ", ".join(rf"\hyperref[{l}]{{\pageref*{{{l}}}}}" for l in seen_lbls)

        def render_clause(cl_md: str) -> str:
            parts: list[str] = []
            pos = 0
            for rm in link_run_re.finditer(cl_md):
                if rm.start() > pos:
                    parts.append(self.render_inline(cl_md[pos:rm.start()], plain_code=True))
                parts.append(render_link_run(rm.group(0)))
                pos = rm.end()
            if pos < len(cl_md):
                parts.append(self.render_inline(cl_md[pos:], plain_code=True))
            return "".join(parts)

        for lineno, ln in enumerate(self.lines, 1):
            s = ln.strip()
            if not s or s.startswith("# ") or s == "[[toc]]" or s.startswith("以下数字"):
                continue
            hm = re.match(r"^##\s+(.*)$", s)
            if hm:
                gt = hm.group(1).strip()
                lbl = self.reg.heading_labels.get((self.stem, lineno), "")
                out.append(rf"\mcsecnotoc{{{esc_tex(gt)}}}{{{lbl}}}" + "\n")
                continue
            if s.startswith("- "):
                indent = len(ln) - len(ln.lstrip(" "))
                entry = s[2:].strip()
                clauses_tex = "；".join(render_clause(cl.strip()) for cl in entry.split("；"))
                if indent >= 4:
                    out.append(
                        rf"{{\leftskip=1.9em\noindent\hangindent=0.8em\hangafter=1 {clauses_tex}\par}}\vspace{{0.2pt}}" + "\n"
                    )
                elif indent >= 2:
                    out.append(
                        rf"{{\leftskip=1.0em\noindent\hangindent=0.9em\hangafter=1 {clauses_tex}\par}}\vspace{{0.2pt}}" + "\n"
                    )
                else:
                    out.append(
                        rf"\noindent\hangindent=1.1em\hangafter=1 {clauses_tex}\par\vspace{{0.2pt}}" + "\n"
                    )
        out.append("\\end{multicols}\n\\endgroup\n")
        return "".join(out)


def build_tikz_pdfs(force: bool, jobs: int) -> None:
    print(f"[1/3] 编译 26 份 TikZ 矢量插图 PDF -> {FIGS_PDF_DIR.relative_to(ROOT)} ...")
    cmd = [
        sys.executable,
        str(TIKZ_DIR / "build_figs.py"),
        "--pdf-dir", str(FIGS_PDF_DIR),
        "--no-svg",
        "-j", str(jobs),
    ]
    if force:
        cmd.append("--force")
    r = subprocess.run(cmd, cwd=ROOT)
    if r.returncode != 0:
        raise RuntimeError("TikZ 矢量插图编译失败")


def load_aux_pages() -> dict[str, str]:
    aux = BUILD_DIR / "main.aux"
    if not aux.exists():
        return {}
    pages: dict[str, str] = {}
    for m in re.finditer(r"\\newlabel\{([^}]+)\}\{\{[^}]*\}\{([^}]*)\}", aux.read_text(encoding="utf-8", errors="replace")):
        if m.group(2):
            pages[m.group(1)] = m.group(2)
    return pages


def generate_tex(reg: AnchorRegistry | None = None) -> tuple[BuildStats, AnchorRegistry]:
    print(f"[2/3] 转换 {len(BOOK_ORDER)} 篇 Markdown -> XeLaTeX ...")
    CHAPS_TEX_DIR.mkdir(parents=True, exist_ok=True)
    shutil.copy2(BOOK_DIR / "preamble.tex", BUILD_DIR / "preamble.tex")
    shutil.copy2(BOOK_DIR / "cover.tex", BUILD_DIR / "cover.tex")

    if reg is None:
        reg = AnchorRegistry()
        reg.scan_all()
    stats = BuildStats()
    aux_pages = load_aux_pages()

    inc_front: list[str] = []
    inc_main: list[str] = []
    inc_back: list[str] = []

    for idx, (stem, kind, meta) in enumerate(BOOK_ORDER):
        conv = ChapterConverter(stem, kind, meta, reg, stats, aux_pages=aux_pages)
        tex = conv.convert()
        out_name = f"sec_{idx:02d}.tex"
        (CHAPS_TEX_DIR / out_name).write_text(tex, encoding="utf-8", newline="\n")
        inc = rf"\input{{chapters/{out_name}}}"
        if kind == "front":
            inc_front.append(inc)
        elif kind in ("appendix", "takeaways", "bib", "index"):
            inc_back.append(inc)
        else:
            inc_main.append(inc)

    main_tex = (
        "% !TEX program = xelatex\n"
        "% !TEX encoding = UTF-8 Unicode\n"
        "% 自动生成，请勿手工编辑：请运行 python scripts/modernc-build-book.py\n"
        "\\documentclass[UTF8, zihao=5, a4paper, openany, oneside]{ctexbook}\n\n"
        "\\input{preamble}\n\n"
        "\\begin{document}\n\n"
        "\\frontmatter\n"
        "\\input{cover}\n\n"
        "% ==================== 目录（单栏学术目录） ====================\n"
        "\\clearpage\n"
        "\\thispagestyle{plain}\n"
        "\\phantomsection\n"
        "\\label{mc:toc}\n"
        "\\pdfbookmark[0]{目录}{mc:toc}\n"
        "\\markboth{目录}{}\n"
        "\\vspace*{1.1cm}\n"
        "{\\noindent\\fontsize{20}{27}\\selectfont\\sffamily\\bfseries\\color{InkBlack}目\\quad 录\\par}\n"
        "\\vspace{0.65em}{\\noindent\\color{RuleDark}\\hrule height 0.65pt\\par}\\vspace{1.0em}\n"
        "\\makeatletter\n"
        "\\@starttoc{toc}\n"
        "\\makeatother\n"
        "\\clearpage\n\n"
        "\\pagestyle{fancy}\n"
        + "\n".join(inc_front) + "\n\n"
        "\\mainmatter\n"
        "\\pagestyle{fancy}\n"
        + "\n".join(inc_main) + "\n\n"
        "\\backmatter\n"
        "\\pagestyle{fancy}\n"
        + "\n".join(inc_back) + "\n\n"
        "\\end{document}\n"
    )
    (BUILD_DIR / "main.tex").write_text(main_tex, encoding="utf-8", newline="\n")
    print(
        f"  生成完毕：图 {stats.figures} 幅 | 表 {stats.tables} 张 | 代码块 {stats.code_blocks} 个 | "
        f"脚注 {stats.footnotes} 条 | 内部链接 {stats.internal_links} | 外链 {stats.web_links} | "
        f"跨书链接 {stats.external_doc_links} | 未解析链接 {len(stats.unresolved_links)}"
    )
    if stats.unresolved_links:
        print("  [警告] 未解析内部链接（前 15 条）：")
        for st, u in stats.unresolved_links[:15]:
            print(f"    - {st}: {u}")
    return stats, reg


def refresh_index_tex(reg: AnchorRegistry) -> None:
    """利用已收敛的 main.aux 页码重写索引，去除落在同一 PDF 页的重复页码。"""
    aux_pages = load_aux_pages()
    if not aux_pages:
        return
    for idx, (stem, kind, meta) in enumerate(BOOK_ORDER):
        if kind == "index":
            conv = ChapterConverter(stem, kind, meta, reg, BuildStats(), aux_pages=aux_pages)
            (CHAPS_TEX_DIR / f"sec_{idx:02d}.tex").write_text(conv.convert(), encoding="utf-8", newline="\n")
            break


def run_xelatex(passes: int, out_name: str, reg: AnchorRegistry | None = None) -> pathlib.Path:
    print(f"[3/3] 执行 xelatex 编译（共 {passes} 遍以收敛目录、书签与索引页码）...")
    for p in range(1, passes + 1):
        if p == passes and passes >= 2 and reg is not None:
            refresh_index_tex(reg)
        r = subprocess.run(
            ["xelatex", "-interaction=nonstopmode", "-halt-on-error", "main.tex"],
            cwd=BUILD_DIR,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=180,
        )
        if r.returncode != 0:
            tail = "\n".join(r.stdout.splitlines()[-45:])
            raise RuntimeError(f"xelatex 第 {p} 遍编译失败：\n{tail}")
        print(f"  pass {p}/{passes} OK", flush=True)

    log_txt = (BUILD_DIR / "main.log").read_text(encoding="utf-8", errors="replace")
    m_pg = re.search(r"Output written on main\.pdf \((\d+) pages?", log_txt)
    pages = m_pg.group(1) if m_pg else "?"
    missing_chars = sorted(set(re.findall(r"Missing character:.*", log_txt)))
    undef_refs = re.findall(r"LaTeX Warning: Reference `([^']+)' on page \S+ undefined", log_txt)
    overfull = re.findall(r"Overfull \\hbox \(([0-9.]+)pt too wide\)", log_txt)
    big_overfull = [float(x) for x in overfull if float(x) > 10.0]

    dst = BUILD_DIR / out_name
    shutil.copy2(BUILD_DIR / "main.pdf", dst)
    sz_mb = dst.stat().st_size / (1024 * 1024)
    print(f"\n==> 输出完成：{dst}  ({pages} 页, {sz_mb:.2f} MB)")
    print(
        f"    日志检查：缺字警告 {len(missing_chars)} 种 | 未定义引用 {len(undef_refs)} 处 | "
        f"Overfull hbox 总计 {len(overfull)}（>10pt: {len(big_overfull)}）"
    )
    for mc in missing_chars[:15]:
        print(f"    [Missing] {mc}")
    for ur in sorted(set(undef_refs))[:10]:
        print(f"    [UndefRef] {ur}")
    return dst


def main() -> int:
    ap = argparse.ArgumentParser(description="编译《Modern C》中文译本独立 XeLaTeX PDF")
    ap.add_argument("--force-figs", action="store_true", help="强制重编全部 26 张 TikZ 矢量 PDF")
    ap.add_argument("--skip-figs", action="store_true", help="跳过 TikZ PDF 编译步骤")
    ap.add_argument("--tex-only", action="store_true", help="仅生成 .tex 文件，不运行 xelatex")
    ap.add_argument("--passes", type=int, default=3, help="xelatex 编译遍数（默认 3）")
    ap.add_argument("-j", "--jobs", type=int, default=4, help="TikZ 并行编译线程数")
    ap.add_argument("-o", "--output", default="ModernC_zh.pdf", help="输出 PDF 文件名（位于 book/ModernC/build/）")
    args = ap.parse_args()

    BUILD_DIR.mkdir(parents=True, exist_ok=True)
    if not args.skip_figs:
        build_tikz_pdfs(args.force_figs, args.jobs)
    _stats, reg = generate_tex()
    if not args.tex_only:
        run_xelatex(args.passes, args.output, reg=reg)
    return 0


if __name__ == "__main__":
    sys.exit(main())
