#ifndef C23_FALLBACK_H
#define C23_FALLBACK_H

/*
 * 轻量 C23 兼容头，用于在尚未完整实现 ISO/IEC 9899:2024 的 GCC/Clang 上
 * 对《Modern C》（第 3 版）译稿中的独立示例执行自动化编译检查。
 * 真实工程请优先使用原书官方归档自带的完整 c23-fallback.h。
 */
#ifndef __USE_MINGW_ANSI_STDIO
#define __USE_MINGW_ANSI_STDIO 1
#endif

#include <assert.h>
#include <ctype.h>
#include <errno.h>
#include <fenv.h>
#include <float.h>
#include <inttypes.h>
#include <limits.h>
#include <locale.h>
#include <math.h>
#include <setjmp.h>
#include <signal.h>
#include <stdarg.h>
#include <stdatomic.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <tgmath.h>
#include <time.h>

#if !defined(__STDC_VERSION__) || __STDC_VERSION__ < 202311L
#ifndef nullptr
#define nullptr ((void *)0)
#endif
#endif

#endif /* C23_FALLBACK_H */
