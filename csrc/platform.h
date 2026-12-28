/* The two things shim.c needs from the operating system. They live in their
   own file because <windows.h> and nauty.h both define "boolean". */

#ifndef LN_PLATFORM_H
#define LN_PLATFORM_H

/* Seconds on a clock that never goes backwards. */
double ln_now(void);

/* The lowest address this thread's stack may reach, or NULL if unknown. */
const char *ln_stack_low(void);

#endif
