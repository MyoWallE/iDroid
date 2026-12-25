# SPDX-License-Identifier: GPL-3.0-or-later
"""Check the daemon's store readback without requiring the iOS SDK."""
import subprocess
from pathlib import Path
import tempfile
import unittest


def harness():
    source = (Path(__file__).resolve().parents[2] / "guest/dns/idroid-dns.c").read_text()
    check = source[source.index("static int still_published("):source.index("static void publish_service(void) {")]
    return r"""
#include <stdio.h>
#include <string.h>
#define CFSTR(s) (s)
#define SERVICE_KEY "State:/Network/Service/dev.idroid.en0/"
typedef const void *CFPropertyListRef, *CFArrayRef, *CFDictionaryRef;
typedef struct { int ipv4, dns; const char *server; } Store;
typedef Store *SCDynamicStoreRef;
static Store *current;
static int ipv4, dns, servers;
static int refs;
static CFPropertyListRef store_copy(Store *store, const char *key) {
    current = store;
    const void *result = NULL;
    if (!strcmp(key, SERVICE_KEY "DNS") && store->dns) result = &dns;
    if (!strcmp(key, SERVICE_KEY "IPv4") && store->ipv4) result = &ipv4;
    if (result) ++refs;
    return result;
}
static void CFRelease(const void *p) { if (p) --refs; }
static int CFDictionaryGetTypeID(void) { return 1; }
static int CFArrayGetTypeID(void) { return 2; }
static int CFGetTypeID(const void *p) {
    if (p == &dns) return current->dns == 1 ? 1 : 3;
    return p == &servers ? 2 : 1;
}
static const void *CFDictionaryGetValue(const void *p, const char *key) {
    return p == &dns && !strcmp(key, "ServerAddresses") && current->server ? &servers : NULL;
}
static int CFArrayGetCount(const void *p) { return p == &servers && *current->server ? 1 : 0; }
static const void *CFArrayGetValueAtIndex(const void *p, int i) { return current->server; }
static int CFEqual(const void *a, const void *b) { return !strcmp(a, b); }
""" + check + r"""
int main(void) {
    Store cases[] = {{1,1,"127.0.0.1"}, {1,1,NULL}, {1,1,""}, {1,1,"192.0.2.1"},
                     {0,1,"127.0.0.1"}, {1,0,NULL}, {1,2,NULL}};
    for (int i=0; i<7; ++i) printf("%d:%d\n", still_published(&cases[i]), refs);
}
"""


class ServiceStore(unittest.TestCase):
    def test_only_live_loopback_resolver_counts_as_published(self):
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp) / "store"
            subprocess.run(["cc", "-std=c11", "-x", "c", "-", "-o", exe],
                           input=harness(), text=True, check=True)
            got = subprocess.check_output([exe], timeout=5, text=True).splitlines()
            self.assertEqual(got, ["1:0"] + ["0:0"] * 6)


if __name__ == "__main__":
    unittest.main()
