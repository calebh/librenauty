/* The whole interface between Python and nauty. */

#ifndef LN_SHIM_H
#define LN_SHIM_H

#include <stddef.h>

enum { LN_DENSE = 0, LN_SPARSE = 1, LN_TRACES = 2 };

enum {
    LN_OK = 0,
    LN_TIMEOUT = 1,     /* the deadline passed */
    LN_INTERRUPTED = 2, /* tick() asked to stop */
    LN_NO_MEMORY = 3,
    LN_TOO_DEEP = 4,    /* nauty's recursion was about to overflow the stack */
    LN_FAILED = 5       /* anything else; see message */
};

typedef struct {
    /* The graph, as compressed sparse rows. An undirected edge appears in both
       rows and a loop appears once. Nothing here is modified. */
    int n;              /* at least 1 */
    size_t nde;
    size_t *offsets;    /* n entries */
    int *degrees;       /* n entries */
    int *neighbours;    /* nde entries */
    int directed;       /* nonzero if there are directed edges or loops */

    /* What to do. */
    int backend;        /* LN_DENSE, LN_SPARSE or LN_TRACES */
    int want_canon;
    int want_group;     /* collect generators */
    double timeout;     /* seconds; negative for no limit */
    int (*tick)(void);  /* called about 20 times a second, or NULL */

    /* n entries each, owned by the caller. lab and ptn hold the colouring on
       entry, in nauty's format. lab holds the canonical labelling on return. */
    int *lab;
    int *ptn;
    int *orbits;

    /* Results, released by ln_release(). */
    size_t num_generators;
    size_t *generator_ends; /* where each generator stops in the next two */
    int *moved_from;
    int *moved_to;
    size_t num_factors;     /* the group order is the product of these */
    unsigned long long *factors;
    char message[256];
} ln_job;

/* Runs one search and returns one of the LN_ codes above. */
int ln_run(ln_job *job);
void ln_release(ln_job *job);

/* Writes the canonical graph to out: n degrees, then nde neighbours with each
   row sorted. lab is the canonical labelling. Returns LN_OK or LN_NO_MEMORY. */
int ln_canonical_edges(int n, size_t *offsets, int *degrees, int *neighbours,
                       int *lab, int *out);
const char *ln_nauty_version(void);

/* For tests: make the nth allocation from now fail in this thread. A negative
   number turns this off. Returns how many allocations were left to go. */
long long ln_fail_allocation(long long nth);

#endif
