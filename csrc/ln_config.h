/* Platform settings for the vendored nauty headers.

   nauty normally learns these from its configure script. The handful that
   differ between the compilers we support are decided here instead. */

#ifndef LN_CONFIG_H
#define LN_CONFIG_H

#if defined(_MSC_VER)
#define LN_THREAD_LOCAL __declspec(thread)
#define LN_NORETURN __declspec(noreturn)
#define LN_GNU_BUILTINS 0
#else
#define LN_THREAD_LOCAL __thread
#define LN_NORETURN __attribute__((noreturn))
#define LN_GNU_BUILTINS 1
#endif

#if defined(_WIN32)
#define LN_HAVE_UNISTD_H 0
#else
#define LN_HAVE_UNISTD_H 1
#endif

#if defined(__aarch64__)
#define LN_IS_ARM64 1
#else
#define LN_IS_ARM64 0
#endif

#if defined(_MSC_VER)
/* nauty.h's own versions for this compiler do not work: its bit scan reads
   through an uninitialised pointer, and its popcount needs an x86
   instruction. nauty.h lets us define both first. */
#include <intrin.h>

static __inline int
ln_leading_zeros(unsigned __int64 x)
{
    unsigned long index;

    _BitScanReverse64(&index, x);
    return 63 - (int)index;
}

static __inline int
ln_popcount(unsigned __int64 x)
{
    x = x - ((x >> 1) & 0x5555555555555555ULL);
    x = (x & 0x3333333333333333ULL) + ((x >> 2) & 0x3333333333333333ULL);
    x = (x + (x >> 4)) & 0x0F0F0F0F0F0F0F0FULL;
    return (int)((x * 0x0101010101010101ULL) >> 56);
}

#define FIRSTBITNZ(x) (ln_leading_zeros(x))
#define POPCOUNT(x) (ln_popcount(x))
#endif

#endif
