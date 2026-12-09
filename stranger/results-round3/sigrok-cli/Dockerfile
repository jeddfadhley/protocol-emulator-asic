FROM ubuntu:24.04
ENV DEBIAN_FRONTEND=noninteractive
# apt job: Ubuntu's sigrok-cli package
RUN apt-get update && apt-get install -y sigrok-cli git python3 python3-numpy ca-certificates \
    autoconf automake libtool pkg-config libglib2.0-dev python3-dev libsigrok-dev make gcc g++ && \
    (sigrok-cli --version; dpkg -l | grep -E 'sigrok|libsigrokdecode') > /versions.txt
# source job: libsigrokdecode at the pinned commit + sigrok-cli 0.7.2 into ~/srd
RUN git clone -q https://github.com/sigrokproject/libsigrokdecode.git /build/libsigrokdecode && \
    git -C /build/libsigrokdecode checkout -q 71f451443029322d57376214c330b518efd84f88 && \
    cd /build/libsigrokdecode && ./autogen.sh && ./configure --prefix=/root/srd && make -j8 install
RUN git clone -q -b sigrok-cli-0.7.2 https://github.com/sigrokproject/sigrok-cli.git /build/sigrok-cli && \
    cd /build/sigrok-cli && ./autogen.sh && PKG_CONFIG_PATH=/root/srd/lib/pkgconfig ./configure --prefix=/root/srd && make -j8 install && \
    LD_LIBRARY_PATH=/root/srd/lib /root/srd/bin/sigrok-cli --version >> /versions.txt
