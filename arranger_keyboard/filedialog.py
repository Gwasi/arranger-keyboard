"""Native file picker helpers (macOS)."""


def open_style_file():
    """Ask the user for a Yamaha style file and return its path, or None."""
    try:
        import AppKit
        panel = AppKit.NSOpenPanel.openPanel()
        panel.setTitle_("Import Yamaha Style")
        panel.setCanChooseFiles_(True)
        panel.setCanChooseDirectories_(False)
        panel.setAllowsMultipleSelection_(False)
        panel.setAllowedFileTypes_([
            "sty", "STY", "prs", "PRS", "sst", "SST", "bcs", "BCS",
        ])
        if panel.runModal() == AppKit.NSFileHandlingPanelOKButton:
            urls = panel.URLs()
            if urls and len(urls) > 0:
                return str(urls[0].path())
    except Exception as exc:
        print("File dialog unavailable (%s)." % exc)
    return None
