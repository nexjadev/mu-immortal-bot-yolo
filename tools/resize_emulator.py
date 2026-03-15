"""
resize_emulator.py
------------------
Detecta la ventana de BlueStacks, la activa y la redimensiona a 1280x720.

Uso:
    python tools/resize_emulator.py

Opciones:
    --title   Subcadena del título de la ventana (default: "BlueStacks")
    --width   Ancho objetivo en píxeles        (default: 1280)
    --height  Alto objetivo en píxeles         (default: 720)

Ejemplos:
    python tools/resize_emulator.py
    python tools/resize_emulator.py --title "BlueStacks App Player" --width 1280 --height 720
"""

import argparse
import sys
import time

try:
    import pygetwindow as gw
except ImportError:
    print("[ERROR] pygetwindow no instalado. Ejecuta: pip install pygetwindow", file=sys.stderr)
    sys.exit(1)


# ---------------------------------------------------------------------------
# Constantes por defecto
# ---------------------------------------------------------------------------
DEFAULT_TITLE  = "BlueStacks"
DEFAULT_WIDTH  = 1280
DEFAULT_HEIGHT = 720

ACTIVATE_WAIT  = 0.5   # segundos de espera tras activar la ventana


# ---------------------------------------------------------------------------
# Lógica principal
# ---------------------------------------------------------------------------

def find_window(title: str) -> gw.Win32Window | None:
    """
    Busca la primera ventana cuyo título contenga `title` (case-insensitive).
    Retorna el objeto ventana o None si no se encuentra.
    """
    title_lower = title.lower()
    matches = [w for w in gw.getAllWindows() if title_lower in w.title.lower()]

    if not matches:
        return None

    if len(matches) > 1:
        print(f"[WARN] Se encontraron {len(matches)} ventanas con '{title}':")
        for i, w in enumerate(matches):
            print(f"       [{i}] {w.title}")
        print(f"[INFO] Usando la primera: '{matches[0].title}'")

    return matches[0]


def activate_window(win: gw.Win32Window) -> None:
    """Restaura (si está minimizada) y pone la ventana en primer plano."""
    if win.isMinimized:
        win.restore()
        time.sleep(ACTIVATE_WAIT)

    win.activate()
    time.sleep(ACTIVATE_WAIT)


def resize_window(win: gw.Win32Window, width: int, height: int) -> None:
    """Aplica el tamaño exacto a la ventana sin mover su posición."""
    win.resizeTo(width, height)


def report(win: gw.Win32Window) -> None:
    """Imprime el estado final de la ventana."""
    print(f"[OK] Ventana    : '{win.title}'")
    print(f"[OK] Posición   : ({win.left}, {win.top})")
    print(f"[OK] Dimensiones: {win.width}x{win.height}")


# ---------------------------------------------------------------------------
# Punto de entrada
# ---------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(
        description="Redimensiona la ventana de BlueStacks a las dimensiones indicadas."
    )
    parser.add_argument("--title",  default=DEFAULT_TITLE,
                        help=f"Subcadena del título de la ventana (default: '{DEFAULT_TITLE}')")
    parser.add_argument("--width",  type=int, default=DEFAULT_WIDTH,
                        help=f"Ancho objetivo en píxeles (default: {DEFAULT_WIDTH})")
    parser.add_argument("--height", type=int, default=DEFAULT_HEIGHT,
                        help=f"Alto objetivo en píxeles (default: {DEFAULT_HEIGHT})")
    args = parser.parse_args()

    print(f"[INFO] Buscando ventana con título que contenga: '{args.title}'")

    win = find_window(args.title)

    if win is None:
        print(f"\n[ERROR] No se encontró ninguna ventana con '{args.title}'.")
        print("        Asegúrate de que BlueStacks esté abierto y visible en la barra de tareas.")
        sys.exit(1)

    print(f"[INFO] Ventana encontrada: '{win.title}'")
    print(f"[INFO] Estado actual     : {win.width}x{win.height} | pos=({win.left}, {win.top})")
    print(f"[INFO] Redimensionando a : {args.width}x{args.height} ...")

    activate_window(win)
    resize_window(win, args.width, args.height)

    # Pequeña pausa para que Windows aplique el cambio antes de leer el nuevo tamaño
    time.sleep(0.3)

    report(win)


if __name__ == "__main__":
    main()
