/*
 * The host's time, as a machine can read it: by KVM's own clock for that, which
 * goes on by itself while the machine's clocks are skipped ahead.
 */
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

static int64_t read_ns(clockid_t id)
{
	struct timespec t;
	if (clock_gettime(id, &t)) {
		perror("a clock cannot be read");
		exit(2);
	}
	return t.tv_sec * 1000000000ll + t.tv_nsec;
}

/* Ends the program where there is none: nothing is told by the wrong clock. */
static clockid_t host_clock(void)
{
	for (int i = 0; i < 8; i++) {
		char path[64], name[64] = "";
		snprintf(path, sizeof path, "/sys/class/ptp/ptp%d/clock_name", i);
		int of = open(path, O_RDONLY);
		if (of < 0)
			continue;
		ssize_t got = read(of, name, sizeof name - 1);
		close(of);
		if (got <= 0 || strncmp(name, "KVM virtual PTP", 15))
			continue;
		snprintf(path, sizeof path, "/dev/ptp%d", i);
		of = open(path, O_RDONLY);
		if (of < 0) {
			perror(path);
			exit(2);
		}
		/* As the kernel makes a clock's id of an open file. */
		return (~(clockid_t)of << 3) | 3;
	}
	fprintf(stderr, "KVM gives this machine no clock of the host's\n");
	exit(2);
}
