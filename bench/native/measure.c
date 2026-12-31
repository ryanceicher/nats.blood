// The Python driver's high-water mark would contaminate wait4 after exec.
// Fork here so the measured process inherits only this tiny launcher.
#define _DEFAULT_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <sys/resource.h>
#include <sys/wait.h>
#include <unistd.h>
#include <errno.h>
#include <signal.h>
#ifdef __linux__
#include <sys/prctl.h>
#endif

int main(int argc, char **argv) {
    if (argc < 2) return 2;
    pid_t parent = getpid();
    pid_t pid = fork();
    if (pid < 0) { perror("fork"); return 1; }
    if (pid == 0) {
#ifdef __linux__
        if (prctl(PR_SET_PDEATHSIG, SIGKILL) || getppid() != parent) _exit(1);
#endif
        alarm(120);
        execv(argv[1], &argv[1]);
        perror("execv");
        _exit(127);
    }
    struct rusage ru;
    int status;
    while (wait4(pid, &status, 0, &ru) < 0) {
        if (errno == EINTR) continue;
        perror("wait4");
        return 1;
    }
    if (!WIFEXITED(status)) {
        fprintf(stderr, "benchmark failed with signal %d\n", WTERMSIG(status));
        return 1;
    }
    if (WEXITSTATUS(status)) return WEXITSTATUS(status);
    printf("%ld %lld %lld\n", ru.ru_maxrss,
           (long long)ru.ru_utime.tv_sec * 1000000 + ru.ru_utime.tv_usec,
           (long long)ru.ru_stime.tv_sec * 1000000 + ru.ru_stime.tv_usec);
    return 0;
}
