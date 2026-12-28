/* Included at the end of nauty.h.

   nauty was written for programs that own their process: it calls exit() when
   memory runs out and prints to stderr. Inside Python neither is acceptable,
   so nauty's source is compiled with these calls sent to shim.c. */

#ifndef LN_HOOKS_H
#define LN_HOOKS_H

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/* Nonzero when the running search should give up. */
int ln_should_stop(void);

/* Records one integer factor of the group order. */
void ln_factor(int factor);

void *ln_malloc(size_t size);
void *ln_calloc(size_t count, size_t size);
void *ln_realloc(void *pointer, size_t size);
void ln_free(void *pointer);
LN_NORETURN void ln_exit(int code);
int ln_fprintf(FILE *stream, const char *format, ...);

#ifndef LN_SHIM
#undef malloc
#undef calloc
#undef realloc
#undef free
#undef exit
#undef fprintf
#define malloc(size) ln_malloc(size)
#define calloc(count, size) ln_calloc(count, size)
#define realloc(pointer, size) ln_realloc(pointer, size)
#define free(pointer) ln_free(pointer)
#define exit(code) ln_exit(code)
#define fprintf ln_fprintf
#endif

#endif
