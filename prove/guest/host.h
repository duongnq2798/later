/*
 * The host's time, as a program in a machine can read it: from the clock that
 * KVM gives a machine for this, which goes on by itself while the machine's own
 * clocks are moved ahead. What these gain on it was skipped, and a host that is
 * slow for a moment slows both.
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

/* Ends the program where there is none. */
static clockid_t host_clock(void)
{
	for (int i = 0; i < 8; i++) {
		char path[64], name[64] = "";
		snprintf(path, sizeof path, "/sys/class/ptp/ptp%d/clock_name", i);
		int file = open(path, O_RDONLY);
		if (file < 0)
			continue;
		ssize_t got = read(file, name, sizeof name - 1);
		close(file);
		if (got <= 0 || strncmp(name, "KVM virtual PTP", 15))
			continue;
		snprintf(path, sizeof path, "/dev/ptp%d", i);
		file = open(path, O_RDONLY);
		if (file < 0) {
			perror(path);
			exit(2);
		}
		/* The kernel's way to name the clock behind an open file. */
		return (~(clockid_t)file << 3) | 3;
	}
	fprintf(stderr, "KVM gives this machine no clock of the host's\n");
	exit(2);
}
