#if defined(__linux__)
#define _GNU_SOURCE /* pthread_getattr_np */
#endif

#include "platform.h"

#include <stddef.h>

#if defined(_WIN32)

#include <windows.h>

double
ln_now(void)
{
    LARGE_INTEGER count, frequency;

    QueryPerformanceCounter(&count);
    QueryPerformanceFrequency(&frequency);
    return (double)count.QuadPart / (double)frequency.QuadPart;
}

const char *
ln_stack_low(void)
{
    ULONG_PTR low, high;

    GetCurrentThreadStackLimits(&low, &high);
    return (const char *)low;
}

#else

#include <pthread.h>
#include <time.h>

double
ln_now(void)
{
    struct timespec t;

    clock_gettime(CLOCK_MONOTONIC, &t);
    return (double)t.tv_sec + 1e-9 * (double)t.tv_nsec;
}

const char *
ln_stack_low(void)
{
#if defined(__APPLE__)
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

#endif
