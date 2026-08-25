FROM ubuntu:22.04

ENV DEBIAN_FRONTEND=noninteractive

RUN apt-get update && apt-get install -y --no-install-recommends \
    python3 python3-pip \
    xvfb x11vnc novnc websockify fluxbox supervisor x11-utils curl feh \
    libsdl2-image-2.0-0 libsdl2-mixer-2.0-0 libsdl2-ttf-2.0-0 \
    ffmpeg retroarch libretro-core-info \
    libretro-gambatte libretro-mgba libretro-snes9x libretro-genesisplusgx \
    libretro-beetle-pce-fast libretro-beetle-psx libretro-beetle-vb libretro-beetle-wswan \
    libretro-desmume \
    && rm -rf /var/lib/apt/lists/*

RUN python3 -m pip install --no-cache-dir PySDL2==0.9.17 PySDL2-dll==2.32.10

RUN useradd --create-home --shell /bin/bash simulator && mkdir -p /mnt/SDCARD /roms

COPY simulator/entrypoint.sh /usr/local/bin/entrypoint.sh
COPY simulator/start-pyui.sh /usr/local/bin/start-pyui.sh
COPY simulator/supervisord.conf /etc/supervisor/conf.d/simulator.conf
RUN chmod +x /usr/local/bin/entrypoint.sh /usr/local/bin/start-pyui.sh

EXPOSE 5900 6080
ENTRYPOINT ["/usr/local/bin/entrypoint.sh"]
