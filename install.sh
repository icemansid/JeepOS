#!/usr/bin/env bash
#
# JeepOS Installation Script
# Copyright (c) 2026 icemansid
# SPDX-License-Identifier: MIT
#

set -Eeuo pipefail

if (( EUID == 0 )); then
    echo "[FAIL] Run this installer as a normal user, not root." >&2
    exit 1
fi

PROJECT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
VENV_DIR="${PROJECT_DIR}/.venv"
PYTHON="${VENV_DIR}/bin/python"
LOG_DIR="${XDG_STATE_HOME:-${HOME}/.local/state}/jeepos"
LOG_FILE="${LOG_DIR}/install-$(date +%Y%m%d-%H%M%S)-$$.log"
START_TIME=$SECONDS

export PYGAME_HIDE_SUPPORT_PROMPT=1

mkdir -p "$LOG_DIR"
touch "$LOG_FILE"
chmod 600 "$LOG_FILE"

exec > >(tee -a "$LOG_FILE") 2>&1

trap 'echo "[ERROR] Installation failed at line ${LINENO}. Log: ${LOG_FILE}" >&2' ERR

info() {
    printf '\n[INFO] %s\n' "$*"
}

success() {
    printf '[ OK ] %s\n' "$*"
}

warning() {
    printf '[WARN] %s\n' "$*"
}

fail() {
    printf '[FAIL] %s\n' "$*" >&2
    printf 'Installation log: %s\n' "$LOG_FILE" >&2
    exit 1
}

section() {
    printf '\n============================================================\n'
    printf ' %s\n' "$*"
    printf '============================================================\n'
}

section "JeepOS Installer"

echo "Project directory: $PROJECT_DIR"
echo "Installation log:  $LOG_FILE"
echo "Installation user: $(id -un)"
echo "Hostname:          $(hostname)"

# ------------------------------------------------------------
# 1. Validate installation environment
# ------------------------------------------------------------

section "1. Validate installation environment"

[[ -f /etc/os-release ]] ||
    fail "Unable to identify the operating system."

# shellcheck source=/dev/null
source /etc/os-release

[[ "${ID:-}" == "debian" &&
   "${VERSION_CODENAME:-}" == "trixie" ]] ||
    fail "JeepOS currently requires Debian 13 (Trixie)."

[[ "$(dpkg --print-architecture)" == "arm64" ]] ||
    fail "JeepOS currently requires ARM64."

[[ -f "${PROJECT_DIR}/requirements.txt" ]] ||
    fail "requirements.txt was not found."

[[ -f "${PROJECT_DIR}/src/main.py" ]] ||
    fail "JeepOS application files were not found."

command -v sudo >/dev/null ||
    fail "sudo is required."

sudo -v

success "Operating system: ${PRETTY_NAME}"
success "Architecture: ARM64"

cd "$PROJECT_DIR"

# ------------------------------------------------------------
# 2. Install system dependencies
# ------------------------------------------------------------

section "2. Install system dependencies"

PACKAGES=(
    git
    usbutils
    python3
    python3-venv
    python3-dev
    build-essential
    pkg-config
    libsdl2-dev
    libsdl2-image-dev
    libsdl2-mixer-dev
    libsdl2-ttf-dev
    libfreetype-dev
    libportmidi-dev
    libjpeg-dev
    libpng-dev
)

sudo apt-get update

sudo apt-get install -y --no-install-recommends "${PACKAGES[@]}"

python3 -c \
    'import sys; sys.exit(0 if sys.version_info[:2] == (3, 13) else 1)' ||
    fail "Python 3.13 is required."

success "Python: $(python3 --version)"
success "System SDL2: $(pkg-config --modversion sdl2)"

# ------------------------------------------------------------
# 3. Verify hardware permissions
# ------------------------------------------------------------

section "3. Verify hardware permissions"

MISSING_GROUPS=()
CURRENT_GROUPS="$(id -nG)"

for group in dialout video render input; do
    if [[ " $CURRENT_GROUPS " == *" $group "* ]]; then
        success "Group membership: $group"
    else
        warning "Missing group membership: $group"
        MISSING_GROUPS+=("$group")
    fi
done

if (( ${#MISSING_GROUPS[@]} > 0 )); then
    GROUP_LIST="$(IFS=,; echo "${MISSING_GROUPS[*]}")"

    echo
    echo "Required permissions can be added with:"
    echo "  sudo usermod -aG ${GROUP_LIST} $(id -un)"
    echo
    echo "Log out and back in before rerunning the installer."

    fail "Required hardware permissions are missing."
fi

if [[ -e /dev/dri/card0 ]]; then
    success "DRM graphics device detected."
else
    warning "DRM graphics device not detected."
fi

# ------------------------------------------------------------
# 4. Create Python virtual environment
# ------------------------------------------------------------

section "4. Configure Python virtual environment"

if [[ ! -e "$VENV_DIR" ]]; then
    info "Creating Python virtual environment."
    python3 -m venv "$VENV_DIR"
else
    info "Reusing existing Python virtual environment."
fi

[[ -x "$PYTHON" && -f "${VENV_DIR}/pyvenv.cfg" ]] ||
    fail "Existing virtual environment is invalid."

"$PYTHON" -c \
    'import sys; sys.exit(0 if sys.version_info[:2] == (3, 13) else 1)' ||
    fail "Virtual environment must use Python 3.13."

"$PYTHON" -I - "$VENV_DIR" <<'PYTHON'
import sys
from pathlib import Path

expected = Path(sys.argv[1]).resolve()
actual = Path(sys.prefix).resolve()

if sys.prefix == sys.base_prefix or actual != expected:
    raise SystemExit(
        "Invalid Python virtual environment."
    )

config = (expected / "pyvenv.cfg").read_text()

for line in config.splitlines():
    key, separator, value = line.partition("=")

    if (
        separator
        and key.strip().lower() == "include-system-site-packages"
        and value.strip().lower() == "false"
    ):
        break
else:
    raise SystemExit(
        "Virtual environment must exclude system site-packages."
    )

print("Virtual environment isolation verified.")
PYTHON

"$PYTHON" -m pip install --upgrade pip setuptools wheel

success "Virtual environment ready."

# ------------------------------------------------------------
# Native Pygame verification helper
# ------------------------------------------------------------

verify_native_pygame() {
    "$PYTHON" - <<'PY'
import ctypes
import subprocess
import sys

try:
    import pygame
    import pygame.base

    system_version = tuple(
        int(part)
        for part in subprocess.check_output(
            ["pkg-config", "--modversion", "sdl2"],
            text=True,
        ).strip().split(".")
    )

    linked_version = pygame.get_sdl_version(linked=True)

    if linked_version != system_version:
        raise RuntimeError(
            f"SDL2 mismatch: linked={linked_version}, "
            f"system={system_version}"
        )

    # Resolve SDL symbols through the actual Pygame extension.
    sdl = ctypes.CDLL(pygame.base.__file__)

    sdl.SDL_GetNumVideoDrivers.restype = ctypes.c_int
    sdl.SDL_GetVideoDriver.argtypes = [ctypes.c_int]
    sdl.SDL_GetVideoDriver.restype = ctypes.c_char_p

    drivers = [
        sdl.SDL_GetVideoDriver(i).decode()
        for i in range(sdl.SDL_GetNumVideoDrivers())
    ]

    linkage = subprocess.check_output(
        ["ldd", pygame.base.__file__],
        text=True,
    )

    sdl_lines = [
        line.strip()
        for line in linkage.splitlines()
        if "libSDL2-2.0.so.0 =>" in line
    ]

    if not any(
        "=> /lib/" in line or "=> /usr/lib/" in line
        for line in sdl_lines
    ):
        raise RuntimeError("System SDL2 linkage not verified")

    if "kmsdrm" not in [driver.lower() for driver in drivers]:
        raise RuntimeError("KMSDRM support is unavailable")

    print(f"Pygame: {pygame.version.ver}")
    print(f"SDL2: {linked_version}")
    print(f"Video drivers: {', '.join(drivers)}")

    for line in sdl_lines:
        print(f"SDL2 linkage: {line}")

    print("Native Pygame verification passed.")

except Exception as exc:
    print(f"Native Pygame verification failed: {exc}")
    sys.exit(1)
PY
}

# ------------------------------------------------------------
# 5. Install Python dependencies
# ------------------------------------------------------------

section "5. Install Python dependencies"

PYGAME_REQUIREMENT="$(
    grep -E '^pygame==[^[:space:]]+$' requirements.txt
)" || fail "Pinned Pygame requirement was not found."

[[ -n "$PYGAME_REQUIREMENT" ]] ||
    fail "Pinned Pygame requirement was not found."

if verify_native_pygame; then
    info "Existing native Pygame installation detected."

    "$PYTHON" -m pip install \
        --no-binary=pygame \
        --no-cache-dir \
        -r requirements.txt
else
    info "Installing Python dependencies."
    info "Native Pygame compilation may take 15 minutes or longer."

    "$PYTHON" -m pip install \
        --no-binary=pygame \
        --no-cache-dir \
        -r requirements.txt
fi

if ! verify_native_pygame; then
    info "Rebuilding Pygame against system SDL2."

    "$PYTHON" -m pip install \
        --force-reinstall \
        --no-deps \
        --no-binary=pygame \
        --no-cache-dir \
        "$PYGAME_REQUIREMENT"

    verify_native_pygame ||
        fail "Native Pygame verification failed after installation."
fi

"$PYTHON" -m pip check

success "Python dependencies installed and verified."

# ------------------------------------------------------------
# 6. Run automated regression tests
# ------------------------------------------------------------

section "6. Run automated regression tests"

SDL_VIDEODRIVER=dummy \
SDL_AUDIODRIVER=dummy \
"$PYTHON" -m unittest discover -s tests/unit -q

success "Automated regression tests passed."

# ------------------------------------------------------------
# 7. Installation summary
# ------------------------------------------------------------

section "7. Installation complete"

ELAPSED=$((SECONDS - START_TIME))

echo "Project:      JeepOS"
echo "Directory:    $PROJECT_DIR"
echo "Python:       $("$PYTHON" --version)"
echo "SDL2:         $(pkg-config --modversion sdl2)"
echo "Duration:     $((ELAPSED / 60))m $((ELAPSED % 60))s"
echo "Log:          $LOG_FILE"

if command -v git >/dev/null &&
   git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
    echo "Git revision: $(git rev-parse --short HEAD)"
fi

echo
echo "Launch the terminal simulator:"
echo "  cd \"$PROJECT_DIR\""
echo "  source .venv/bin/activate"
echo "  python -m src.main --source simulator --display terminal"

echo
echo "Launch the graphical simulator:"
echo "  python -m src.main --source simulator --display graphics"

echo
echo "Launch the vehicle dashboard:"
echo "  python -m src.main --source obd --display graphics"

echo
success "JeepOS installation completed successfully."
