FROM ubuntu:22.04

ENV DEBIAN_FRONTEND=noninteractive

ARG PYUI_THEMES_COMMIT=c2fd1d38242d09c00c8a3814d36f5257a3aea008

RUN apt-get update && apt-get install -y --no-install-recommends \
    python3 python3-pip \
    xvfb x11vnc novnc websockify fluxbox supervisor x11-utils xdotool curl feh jq p7zip-full iputils-ping \
    libsdl2-image-2.0-0 libsdl2-mixer-2.0-0 libsdl2-ttf-2.0-0 \
    ffmpeg retroarch libretro-core-info \
    libretro-gambatte libretro-mgba libretro-snes9x libretro-genesisplusgx \
    libretro-beetle-pce-fast libretro-beetle-psx libretro-beetle-vb libretro-beetle-wswan \
    libretro-desmume \
    && rm -rf /var/lib/apt/lists/*

RUN python3 -m pip install --no-cache-dir PySDL2==0.9.17 PySDL2-dll==2.32.10

RUN mkdir -p /opt/simulator-themes /tmp/simulator-theme-archives /tmp/simulator-theme-extract \
    && for theme in Avocado Black Grape; do \
        curl --fail --location --silent --show-error \
            "https://raw.githubusercontent.com/spruceUI/PyUI-Themes/${PYUI_THEMES_COMMIT}/PackedThemes/${theme}.7z" \
            --output "/tmp/simulator-theme-archives/${theme}.7z"; \
    done \
    && printf '%s\n' \
        'a001b35cb23806ce7543ed5b6b23185d6f549cfaad4115a0f51a29b055540267  /tmp/simulator-theme-archives/Avocado.7z' \
        'e1d9f92cbaa7d889f0438725f9663536426ac89522d75d6a6a0e57216fd19e73  /tmp/simulator-theme-archives/Black.7z' \
        '1fa68d5410cfeb75ab09aa2425ba5bec3f763255328c02a689c0bd27323641c6  /tmp/simulator-theme-archives/Grape.7z' \
        | sha256sum --check - \
    && for archive in /tmp/simulator-theme-archives/*.7z; do \
        7z x -y "$archive" -o/tmp/simulator-theme-extract >/dev/null; \
    done \
    && cp -a /tmp/simulator-theme-extract/mnt/SDCARD/Themes/. /opt/simulator-themes/ \
    && rm -rf /tmp/simulator-theme-archives /tmp/simulator-theme-extract

RUN useradd --create-home --shell /bin/bash simulator && mkdir -p /mnt/SDCARD /roms

COPY simulator/entrypoint.sh /usr/local/bin/entrypoint.sh
COPY simulator/healthcheck.sh /usr/local/bin/healthcheck.sh
COPY simulator/start-principal.sh /usr/local/bin/start-principal.sh
COPY simulator/supervisord.conf /etc/supervisor/conf.d/simulator.conf
RUN chmod +x /usr/local/bin/entrypoint.sh /usr/local/bin/healthcheck.sh /usr/local/bin/start-principal.sh

EXPOSE 5900 6080
ENTRYPOINT ["/usr/local/bin/entrypoint.sh"]
