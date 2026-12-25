// SPDX-License-Identifier: GPL-3.0-or-later
// No addresses or account information leave the guest. The libc lookup comes first.
#include <arpa/inet.h>
#include <ifaddrs.h>
#include <netdb.h>
#include <net/if.h>
#include <poll.h>
#include <stdio.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/sysctl.h>
#include <unistd.h>

static int udp(void) {
  unsigned char q[] = {0x7d,0xa3,1,0,0,1,0,0,0,0,0,0,7,'e','x','a','m','p','l','e',3,'c','o','m',0,0,1,0,1};
  struct sockaddr_in peer = {.sin_len=sizeof peer, .sin_family=AF_INET,
    .sin_port=htons(53), .sin_addr.s_addr=htonl(INADDR_LOOPBACK)};
  int fd = socket(AF_INET, SOCK_DGRAM, 0);
  if (fd < 0) return -1;
  int result = -2;
  if (sendto(fd,q,sizeof q,0,(struct sockaddr*)&peer,sizeof peer)==sizeof q) {
    struct pollfd event = {.fd=fd, .events=POLLIN};
    result = -3;
    if (poll(&event,1,6000)>0) {
      unsigned char r[512];
      ssize_t n=recv(fd,r,sizeof r,0);
      result = n >= 12 && !memcmp(q,r,2) && (r[2]&128) && !(r[3]&15) ? r[7] : -4;
    }
  }
  close(fd);
  return result;
}
int main(void) {
  setvbuf(stdout, NULL, _IONBF, 0);
  const char name[]="example.com.";
  for (int i=0; i<3; ++i) {
    sleep(i ? 12 : 25);
    struct ifaddrs* list=NULL;
    int up=0;
    if (!getifaddrs(&list)) {
      for (struct ifaddrs* a=list; a; a=a->ifa_next)
        if (a->ifa_addr && a->ifa_addr->sa_family==AF_INET && (a->ifa_flags&IFF_UP) &&
            !strcmp(a->ifa_name,"en0") && ((struct sockaddr_in*)a->ifa_addr)->sin_addr.s_addr) up=1;
      freeifaddrs(list);
    }
    struct addrinfo hints={.ai_family=AF_INET,.ai_socktype=SOCK_STREAM}, *answer=NULL;
    int err=getaddrinfo(name,NULL,&hints,&answer);
    int found=!err && answer && answer->ai_addr && answer->ai_family==AF_INET &&
        ((struct sockaddr_in*)answer->ai_addr)->sin_addr.s_addr;
    if (answer) freeaddrinfo(answer);
    uint32_t addr[16];
    size_t size=sizeof addr;
    int direct=sysctlbyname("net.idroid.resolve4",addr,&size,(void*)name,sizeof name-1);
    int records=udp();
    printf("DNS sample=%d en0=%d libc=%d err=%d direct=%d udp=%d\n",
           i,up,found,err,direct ? -1 : (int)(size/4),records);
  }
  return 0;
}
