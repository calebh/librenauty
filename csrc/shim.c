/* Runs nauty and Traces safely inside a Python process.

   nauty keeps its working storage in thread-local statics and expects to live
   as long as the program. Here every search starts and ends clean: when
   ln_run() returns, for whatever reason, nauty holds no memory. */

#if !defined(_WIN32) && !defined(__APPLE__)
#define _GNU_SOURCE /* pthread_getattr_np */
#endif
#define LN_SHIM
#include "traces.h"
#include "nautinv.h"
#include "shim.h"

#include <limits.h>
#include <setjmp.h>
#include <stdarg.h>
#include <stdint.h>

#if defined(_WIN32)
#include <windows.h>
#else
#include <pthread.h>
#include <time.h>
#endif

#if defined(_MSC_VER)
#define STACK_POINTER() _AddressOfReturnAddress()
#else
#define STACK_POINTER() __builtin_frame_address(0)
#endif

#define TICK_SECONDS 0.05
#define STACK_MARGIN (128 * 1024)

/* Every block nauty allocates is kept on a list, so that nothing is lost when
   a search is cut short. */
typedef union block {
    struct {
        union block *next;
        union block *previous;
    } link;
    double align[2];
} block;

typedef struct {
    ln_job *job;            /* NULL when no search is running */
    jmp_buf bail;           /* where to go when nauty cannot continue */
    int stop;               /* LN_ code that ended the search early */
    double deadline;
    double next_tick;
    const char *stack_low;  /* do not recurse below this address */
    int sweeping;           /* the block list is about to be freed whole */
    block *blocks;
    size_t generator_space; /* allocated sizes of the result arrays */
    size_t moved_space;
    size_t moved;
    size_t factor_space;
} context;

static LN_THREAD_LOCAL context cx;
static LN_THREAD_LOCAL long long fail_after = -1;

static double
now(void)
{
#if defined(_WIN32)
    LARGE_INTEGER count, frequency;

    QueryPerformanceCounter(&count);
    QueryPerformanceFrequency(&frequency);
    return (double)count.QuadPart / (double)frequency.QuadPart;
#else
    struct timespec t;

    clock_gettime(CLOCK_MONOTONIC, &t);
    return (double)t.tv_sec + 1e-9 * (double)t.tv_nsec;
#endif
}

/* The lowest address this thread's stack may reach, or NULL if unknown. */
static const char *
stack_low(void)
{
#if defined(_WIN32)
    ULONG_PTR low, high;

    GetCurrentThreadStackLimits(&low, &high);
    return (const char *)low;
#elif defined(__APPLE__)
    pthread_t self = pthread_self();

    return (const char *)pthread_get_stackaddr_np(self)
           - pthread_get_stacksize_np(self);
#elif defined(__linux__)
    pthread_attr_t attributes;
    void *low = NULL;
    size_t size;

    if (pthread_getattr_np(pthread_self(), &attributes) != 0) return NULL;
    if (pthread_attr_getstack(&attributes, &low, &size) != 0) low = NULL;
    pthread_attr_destroy(&attributes);
    return (const char *)low;
#else
    return NULL;
#endif
}

/* Leaves the search at once. Used where nauty cannot return an error. */
static LN_NORETURN void
bail(int code)
{
    cx.stop = code;
    longjmp(cx.bail, 1);
}

static int
allocation_fails(void)
{
    if (fail_after < 0) return 0;
    return fail_after-- == 0;
}

/* Allocation for results, which outlive the search. */
static void *
grow(void *old, size_t *space, size_t needed, size_t width)
{
    size_t bigger = *space ? *space : 16;
    void *new;

    if (needed <= *space) return old;
    while (bigger < needed) bigger *= 2;
    if (bigger > SIZE_MAX / width || allocation_fails()
        || (new = realloc(old, bigger * width)) == NULL)
        bail(LN_NO_MEMORY);
    *space = bigger;
    return new;
}

/* ------------------------------------------------------------------------ */
/* Called from nauty through ln_hooks.h                                     */

void *
ln_malloc(size_t size)
{
    block *b;

    if (size > SIZE_MAX - sizeof(block) || allocation_fails()
        || (b = malloc(sizeof(block) + size)) == NULL)
        bail(LN_NO_MEMORY);
    b->link.previous = NULL;
    b->link.next = cx.blocks;
    if (cx.blocks) cx.blocks->link.previous = b;
    cx.blocks = b;
    return b + 1;
}

void *
ln_calloc(size_t count, size_t size)
{
    void *p;

    if (size && count > SIZE_MAX / size) bail(LN_NO_MEMORY);
    p = ln_malloc(count * size);
    memset(p, 0, count * size);
    return p;
}

void *
ln_realloc(void *pointer, size_t size)
{
    block *b, *bigger;

    if (pointer == NULL) return ln_malloc(size);
    b = (block *)pointer - 1;
    if (size > SIZE_MAX - sizeof(block) || allocation_fails()
        || (bigger = realloc(b, sizeof(block) + size)) == NULL)
        bail(LN_NO_MEMORY);
    if (bigger->link.next) bigger->link.next->link.previous = bigger;
    if (bigger->link.previous) bigger->link.previous->link.next = bigger;
    else cx.blocks = bigger;
    return bigger + 1;
}

void
ln_free(void *pointer)
{
    block *b;

    if (pointer == NULL || cx.sweeping) return;
    b = (block *)pointer - 1;
    if (b->link.next) b->link.next->link.previous = b->link.previous;
    if (b->link.previous) b->link.previous->link.next = b->link.next;
    else cx.blocks = b->link.next;
    free(b);
}

LN_NORETURN void
ln_exit(int code)
{
    (void)code;
    bail(LN_FAILED);
}

int
ln_fprintf(FILE *stream, const char *format, ...)
{
    va_list arguments;
    int written;

    va_start(arguments, format);
    if (stream == stderr && cx.job)
        written = vsnprintf(cx.job->message, sizeof(cx.job->message), format,
                            arguments);
    else
        written = vfprintf(stream, format, arguments);
    va_end(arguments);
    return written;
}

int
ln_should_stop(void)
{
    double t;

    if (cx.stop) return 1;
    if (cx.stack_low && (uintptr_t)STACK_POINTER() < (uintptr_t)cx.stack_low) {
        cx.stop = LN_TOO_DEEP;
        return 1;
    }
    if (cx.deadline < 0 && cx.job->tick == NULL) return 0;
    t = now();
    if (cx.deadline >= 0 && t >= cx.deadline) {
        cx.stop = LN_TIMEOUT;
        return 1;
    }
    if (cx.job->tick && t >= cx.next_tick) {
        if (cx.job->tick()) {
            cx.stop = LN_INTERRUPTED;
            return 1;
        }
        cx.next_tick = now() + TICK_SECONDS;
    }
    return 0;
}

void
ln_factor(int factor)
{
    ln_job *job = cx.job;
    unsigned long long f = (unsigned long long)factor;
    size_t last = job->num_factors;

    if (factor < 2) return;
    if (last > 0 && job->factors[last - 1] <= ULLONG_MAX / f) {
        job->factors[last - 1] *= f;
        return;
    }
    job->factors = grow(job->factors, &cx.factor_space, last + 1,
                        sizeof(*job->factors));
    job->factors[last] = f;
    job->num_factors = last + 1;
}

/* ------------------------------------------------------------------------ */
/* Collecting results                                                       */

/* Stores only the points a generator moves; most move very few. */
static void
add_generator(const int *perm, int n)
{
    ln_job *job = cx.job;
    size_t moved = cx.moved, space;
    int i;

    for (i = 0; i < n; ++i) moved += perm[i] != i;
    space = cx.moved_space;
    job->moved_from = grow(job->moved_from, &space, moved, sizeof(int));
    job->moved_to = grow(job->moved_to, &cx.moved_space, moved, sizeof(int));
    job->generator_ends = grow(job->generator_ends, &cx.generator_space,
                               job->num_generators + 1, sizeof(size_t));
    for (i = 0; i < n; ++i)
        if (perm[i] != i) {
            job->moved_from[cx.moved] = i;
            job->moved_to[cx.moved++] = perm[i];
        }
    job->generator_ends[job->num_generators++] = cx.moved;
}

static void
on_nauty_generator(int count, int *perm, int *orbits, int numorbits,
                   int stabvertex, int n)
{
    (void)count; (void)orbits; (void)numorbits; (void)stabvertex;
    add_generator(perm, n);
}

static void
on_traces_generator(int count, int *perm, int n)
{
    (void)count;
    add_generator(perm, n);
}

/* Applies the canonical labelling to the graph. nauty and Traces also build
   this graph themselves, but in a different form for each backend. */
static void
build_canonical_graph(ln_job *job)
{
    int *position, n = job->n, i, j;
    size_t next = 0;
    sparsegraph canon;

    position = ln_malloc(n * sizeof(int));
    if (allocation_fails()
        || (job->canon_degrees = malloc(n * sizeof(int))) == NULL
        || (job->canon_neighbours = malloc((job->nde + 1) * sizeof(int)))
               == NULL)
        bail(LN_NO_MEMORY);
    for (i = 0; i < n; ++i) position[job->lab[i]] = i;

    SG_INIT(canon);
    canon.nv = n;
    canon.nde = job->nde;
    canon.v = ln_malloc(n * sizeof(size_t));
    canon.d = job->canon_degrees;
    canon.e = job->canon_neighbours;
    for (i = 0; i < n; ++i) {
        int from = job->lab[i];
        const int *row = job->neighbours + job->offsets[from];

        canon.v[i] = next;
        canon.d[i] = job->degrees[from];
        for (j = 0; j < canon.d[i]; ++j) canon.e[next++] = position[row[j]];
    }
    sortlists_sg(&canon);
}

/* ------------------------------------------------------------------------ */
/* The three searches. Each returns nauty's errstatus.                      */

static int
run_dense(ln_job *job)
{
    static DEFAULTOPTIONS_GRAPH(graph_options);
    static DEFAULTOPTIONS_DIGRAPH(digraph_options);
    optionblk options = job->directed ? digraph_options : graph_options;
    statsblk stats;
    int n = job->n, m = SETWORDSNEEDED(n), i, j;
    graph *g = ln_calloc((size_t)m * n, sizeof(graph));
    graph *canon = job->want_canon ? ln_malloc((size_t)m * n * sizeof(graph))
                                   : NULL;

    for (i = 0; i < n; ++i) {
        const int *row = job->neighbours + job->offsets[i];

        for (j = 0; j < job->degrees[i]; ++j)
            ADDELEMENT(GRAPHROW(g, i, m), row[j]);
    }
    options.getcanon = job->want_canon;
    options.defaultptn = FALSE;
    options.userautomproc = job->want_group ? on_nauty_generator : NULL;
    densenauty(g, job->lab, job->ptn, job->orbits, &options, &stats, m, n,
               canon);
    return stats.errstatus;
}

static int
run_sparse(ln_job *job, sparsegraph *g)
{
    static DEFAULTOPTIONS_SPARSEGRAPH(graph_options);
    static DEFAULTOPTIONS_SPARSEDIGRAPH(digraph_options);
    optionblk options = job->directed ? digraph_options : graph_options;
    statsblk stats;
    sparsegraph canon;

    SG_INIT(canon);
    options.getcanon = job->want_canon;
    options.defaultptn = FALSE;
    options.userautomproc = job->want_group ? on_nauty_generator : NULL;
    sparsenauty(g, job->lab, job->ptn, job->orbits, &options, &stats,
                job->want_canon ? &canon : NULL);
    return stats.errstatus;
}

static int
run_traces(ln_job *job, sparsegraph *g)
{
    static DEFAULTOPTIONS_TRACES(default_options);
    TracesOptions options = default_options;
    TracesStats stats;
    sparsegraph canon;

    SG_INIT(canon);
    options.getcanon = job->want_canon;
    options.defaultptn = FALSE;
    options.userautomproc = job->want_group ? on_traces_generator : NULL;
    Traces(g, job->lab, job->ptn, job->orbits, &options, &stats,
           job->want_canon ? &canon : NULL);
    return stats.errstatus;
}

static void
search(ln_job *job)
{
    sparsegraph g;
    int error;

    SG_INIT(g);
    g.nv = job->n;
    g.nde = job->nde;
    g.v = job->offsets;
    g.d = job->degrees;
    g.e = job->neighbours;
    g.vlen = g.dlen = job->n;
    g.elen = job->nde;

    if (job->backend == LN_DENSE) error = run_dense(job);
    else if (job->backend == LN_SPARSE) error = run_sparse(job, &g);
    else error = run_traces(job, &g);

    if (cx.stop) return;
    if (error) {
        if (!job->message[0])
            snprintf(job->message, sizeof(job->message),
                     "nauty reported error %d", error);
        cx.stop = LN_FAILED;
        return;
    }
    if (job->want_canon) build_canonical_graph(job);
}

/* Returns nauty's static storage to its initial state. The freedyn calls only
   forget pointers, which may be stale after a search was cut short; the block
   list is what really frees the memory. */
static void
clean_up(void)
{
    block *b = cx.blocks, *next;

    cx.sweeping = 1;
    nauty_freedyn();
    nautil_freedyn();
    naugraph_freedyn();
    nautinv_freedyn();
    nausparse_freedyn();
    schreier_freedyn();
    traces_freedyn();
    for (; b; b = next) {
        next = b->link.next;
        free(b);
    }
    cx.blocks = NULL;
    cx.sweeping = 0;
}

int
ln_run(ln_job *job)
{
    static LN_THREAD_LOCAL const char *low;
    double start;
    int status;

    job->message[0] = '\0';
    if (cx.job) {
        snprintf(job->message, sizeof(job->message),
                 "a search is already running in this thread");
        return LN_FAILED;
    }
    if (low == NULL) low = stack_low();

    memset(&cx, 0, sizeof(cx));
    cx.job = job;
    cx.stack_low = low ? low + STACK_MARGIN : NULL;
    start = now();
    cx.deadline = job->timeout < 0 ? -1 : start + job->timeout;
    cx.next_tick = start + TICK_SECONDS;
    if (setjmp(cx.bail) == 0) search(job);
    clean_up();
    status = cx.stop;
    cx.job = NULL;
    return status;
}

void
ln_release(ln_job *job)
{
    free(job->canon_degrees);
    free(job->canon_neighbours);
    free(job->generator_ends);
    free(job->moved_from);
    free(job->moved_to);
    free(job->factors);
    job->canon_degrees = job->canon_neighbours = NULL;
    job->moved_from = job->moved_to = NULL;
    job->generator_ends = NULL;
    job->factors = NULL;
}

const char *
ln_nauty_version(void)
{
    return NAUTYVERSION;
}

long long
ln_fail_allocation(long long nth)
{
    long long left = fail_after;

    fail_after = nth;
    return left;
}
