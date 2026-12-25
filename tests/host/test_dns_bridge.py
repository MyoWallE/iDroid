# SPDX-License-Identifier: GPL-3.0-or-later
"""Run the Android DNS stream parser on synthetic replies, without outside traffic."""
from pathlib import Path
import plistlib
import subprocess
import tempfile
import unittest

SOURCE = (Path(__file__).resolve().parents[2] / "kernel/bsd_net.cpp").read_text()
HARNESS = r"""
#include <arpa/inet.h>
#include <sys/socket.h>
#include <unistd.h>
#include <algorithm>
#include <cassert>
#include <cerrno>
#include <cstdio>
#include <cstring>
#include <string>

// Deliver one byte per read even if the sender wrote a whole record.
static ssize_t partial(int fd, void* out, size_t len, int flags) {
  return recv(fd, out, std::min(len, size_t{1}), flags);
}
#define recv partial
""" + SOURCE[SOURCE.index("static bool query_dnsproxyd_stream"):SOURCE.index("// The static NDK resolver")] + r"""
#undef recv
static std::string word(uint32_t v) {
  v = htonl(v);
  return std::string(reinterpret_cast<char*>(&v), 4);
}
static std::string record(const char* addr, std::string alias) {
  sockaddr_in sa{};
  sa.sin_family = AF_INET;
  assert(inet_pton(AF_INET, addr, &sa.sin_addr) == 1);
  return word(1) + word(0) + word(AF_INET) + word(SOCK_STREAM) + word(6) + word(sizeof sa) +
         std::string(reinterpret_cast<char*>(&sa), sizeof sa) + word(alias.size()) + alias;
}
static void test(const std::string& reply, size_t cap, size_t expected) {
  int pair[2];
  assert(socketpair(AF_UNIX, SOCK_STREAM, 0, pair) == 0);
  assert(write(pair[1], reply.data(), reply.size()) == ssize_t(reply.size()));
  shutdown(pair[1], SHUT_WR);
  uint8_t out[9]{};
  const uint8_t want[] = {192,0,2,1,192,0,2,2};
  size_t len = 0;
  query_dnsproxyd_stream(pair[0], "example.com", 11, out, cap, &len);
  assert(len == expected && !memcmp(out, want, len) && out[len] == 0);
  char query[320];
  constexpr char request[] = "getaddrinfo example.com ^ 0 2 1 6 0";
  assert(read(pair[1], query, sizeof query) == ssize_t(sizeof request));
  assert(!memcmp(query, request, sizeof request));
  close(pair[0]);
  close(pair[1]);
}
int main() {
  std::string ok("222", 4);
  auto first = record("192.0.2.1", std::string(180, 'x') + '\0');
  auto second = record("192.0.2.2", "");
  test(ok + record("192.0.2.1", "") + word(0), 8, 4);
  test(ok + first + second + word(0), 8, 8);
  test(ok + first + second + word(0), 5, 4);
  test(ok + first.substr(0, first.size() - 1), 8, 0);
  test(ok + word(0), 8, 0);
  test(std::string("401", 4) + first, 8, 0);
  test(ok + word(1) + std::string(16, 0) + word(1025), 8, 0);
}
"""


class DnsBridgeTest(unittest.TestCase):
    def test_stream(self):
        with tempfile.TemporaryDirectory() as folder:
            exe = Path(folder) / "stream"
            subprocess.run(["c++", "-std=c++20", "-Wall", "-Werror", "-x", "c++", "-", "-o", exe],
                           input=HARNESS, text=True, check=True)
            subprocess.run([exe], cwd=folder, check=True, timeout=5)

    def test_resolver(self):
        import ast
        literal = SOURCE.split("constexpr char kDnsAgentPlist[] =", 1)[1].split(";", 1)[0]
        config = plistlib.loads(ast.literal_eval("(" + literal + ")").encode())
        self.assertEqual(config, {"Class": 0, "Protocol": 0, "InterfaceName": "en0",
                                  "NameServers": ["127.0.0.1"]})


if __name__ == "__main__":
    unittest.main()
