"""Windows-only: crisp multi-resolution window icons and the taskbar app id."""

import os
import sys

import pygame

if sys.platform == "win32":
    import ctypes

    _SM_CXSMICON = 49
    _SM_CYSMICON = 50
    _ICO_SIZES = [16, 20, 24, 32, 40, 48, 64, 96, 128, 256]
    _WM_SETICON = 0x0080
    _ICON_SMALL = 0
    _ICON_BIG = 1
    _LR_LOADFROMFILE = 0x00000010
    _IMAGE_ICON = 1

    def _build_multires_ico(png_path, ico_path):
        """pygame.display.set_icon() converts a single Surface into ONE
        Windows HICON (via SDL's CreateIconIndirect), and Windows itself
        has to scale that one bitmap down for every place it actually
        shows an icon (title bar, taskbar, Alt-Tab, each a different
        size) - its built-in icon scaler is low quality, which is
        exactly why a sharp 512x512 source still looks blurry/
        pixelated once it's on screen. A real .ico file instead embeds
        several PRE-RESIZED images at the standard sizes Windows asks
        for, so the OS just picks the matching one directly with no
        runtime scaling needed at all - this builds that .ico (cached
        to disk, regenerated only if missing or older than the source
        PNG) with each size resized individually using high-quality
        LANCZOS resampling, rather than trusting Pillow's ICO writer to
        resize adequately on its own."""
        if os.path.exists(ico_path) and os.path.getmtime(ico_path) >= os.path.getmtime(png_path):
            return
        from PIL import Image
        source = Image.open(png_path).convert("RGBA")
        sizes = _ICO_SIZES
        frames_by_size = {
            size: (source if size == source.width else source.resize((size, size), Image.LANCZOS))
            for size in sizes
        }
        # Pillow's ICO writer (IcoImagePlugin._save) uses whichever
        # image is passed as the base `im` argument as an upper bound -
        # any requested size bigger than the base gets silently
        # skipped, not resized up. The base has to be the LARGEST
        # frame (everything else in `sizes` is then <= it) for all of
        # them to actually make it into the file - passing the
        # smallest frame as the base here previously meant every size
        # past it was silently dropped, producing a "multi-size" .ico
        # that in practice only had one 16x16 frame in it.
        largest = max(sizes)
        base = frames_by_size[largest]
        other_frames = [frames_by_size[size] for size in sizes if size != largest]
        base.save(ico_path, format="ICO", sizes=[(size, size) for size in sizes], append_images=other_frames)

    def _set_crisp_window_icon(hwnd, ico_path, largest_size):
        """Applies ico_path as BOTH the small (title bar) and big
        (Alt-Tab, and - see below - taskbar) window icons via
        WM_SETICON directly.

        The small icon requests the EXACT pixel size Windows itself
        reports wanting for it (GetSystemMetrics(SM_CXSMICON), title
        bars really are that modest), so it gets the matching pre-
        resized frame out of the .ico with zero scaling. The BIG icon
        deliberately does NOT do the equivalent GetSystemMetrics
        (SM_CXICON) lookup, even though that seems like the analogous
        "ask for the exact size" move - SM_CXICON is a legacy metric
        that reports a conservative 32x32 on modern Windows, nowhere
        near the size the Windows 10/11 taskbar actually renders its
        buttons at. Confirmed as a real, visible bug: with SM_CXICON,
        the RUNNING window's taskbar icon was noticeably blurrier than
        the exe's own PINNED taskbar icon, because a pin reads the icon
        straight out of the exe's embedded PE resource (arbitrary
        resolution) while WM_SETICON's big icon was a 32x32 source the
        taskbar then had to stretch up. Requesting the LARGEST frame in
        the .ico here instead means Windows always has the
        highest-quality source to downscale FROM for whatever a given
        UI surface (taskbar at whatever DPI, Alt-Tab, jump lists) turns
        out to actually need - downscaling a big source always looks
        at least as good as an exact match, unlike upscaling a small
        one.

        Falls back silently (leaving whatever pygame.display.set_icon()
        already set) if anything here fails; this is a visual nicety,
        not something worth crashing startup over."""
        user32 = ctypes.windll.user32
        try:
            cx_small = user32.GetSystemMetrics(_SM_CXSMICON)
            cy_small = user32.GetSystemMetrics(_SM_CYSMICON)

            hicon_small = user32.LoadImageW(
                None, ico_path, _IMAGE_ICON, cx_small, cy_small, _LR_LOADFROMFILE
            )
            hicon_big = user32.LoadImageW(
                None, ico_path, _IMAGE_ICON, largest_size, largest_size, _LR_LOADFROMFILE
            )

            if hicon_small:
                user32.SendMessageW(hwnd, _WM_SETICON, _ICON_SMALL, hicon_small)
            if hicon_big:
                user32.SendMessageW(hwnd, _WM_SETICON, _ICON_BIG, hicon_big)
        except OSError as e:
            print(f"Warning: couldn't apply crisp window icon: {e}")


    def apply_window_icon(png_path, ico_path):
        """Build (if stale) a multi-size .ico from png_path and apply it to the
        pygame window. Never raises: a missing icon must not stop startup."""
        try:
            _build_multires_ico(png_path, ico_path)
            hwnd = pygame.display.get_wm_info()["window"]
            _set_crisp_window_icon(hwnd, ico_path, max(_ICO_SIZES))
        except Exception as e:
            print(f"Warning: couldn't build/apply crisp window icon, keeping the default: {e}")

    def enable_dpi_awareness():
        """Without this, Windows display scaling enlarges the window, so a 1920x1080 window
        can be bigger than the (scaled) desktop and end up with its title bar off-screen."""
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except (OSError, AttributeError):
            pass

    def set_app_id(app_id):
        """Groups the window under its own taskbar entry instead of python.exe's."""
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(app_id)

else:
    def enable_dpi_awareness():
        pass

    def apply_window_icon(png_path, ico_path):
        pass

    def set_app_id(app_id):
        pass
