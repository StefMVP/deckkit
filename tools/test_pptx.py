#!/usr/bin/env python3
"""
Does the PowerPoint file actually look like the deck?

Every html-to-pptx tool claims fidelity and none of them measure it. This
measures it, and it reports the number against a floor rather than on its own,
because a raw "2.1% of pixels differ" means nothing without knowing what two
renders of the *same* file differ by.

  floor   the deck's own PDF (Chromium print) rasterized, against the deck's own
          PNG render (Chromium screenshot). Same engine, same file. Whatever
          this is, it is anti-aliasing and nothing else.
  pptx    the exported .pptx, opened by LibreOffice Impress, printed to PDF and
          rasterized, against that same PNG.

The gap measures this export through a different renderer. It does not bound
Windows PowerPoint behavior. Embedded-font import requires LibreOffice 25.8+.
Inspect rendered fonts and slides; pixel scores alone do not prove embedding.

  ./slides pptx-test <deck> [--mode hybrid|image|native] [--open]

Needs a LibreOffice binary: $SLIDES_SOFFICE, or `soffice` on PATH.
"""
import argparse
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import paths  # noqa: E402

W, H = 1280, 720


def soffice() -> str:
    cand = [os.environ.get("SLIDES_SOFFICE"), shutil.which("soffice"),
            shutil.which("libreoffice")]
    for c in cand:
        if c and os.path.exists(c):
            return c
    raise SystemExit(
        "no LibreOffice found. Set $SLIDES_SOFFICE, or install one:\n"
        "  sudo apt-get install -y libreoffice-impress\n"
        "  # or a no-root AppImage:\n"
        "  curl -sSLO https://appimages.libreitalia.org/LibreOffice-fresh.basic-x86_64.AppImage\n"
        "  chmod +x LibreOffice-fresh.basic-x86_64.AppImage && "
        "./LibreOffice-fresh.basic-x86_64.AppImage --appimage-extract")


def require_embedded_font_import(binary: str) -> str:
    version = subprocess.run([binary, "--version"], check=True,
                             capture_output=True, text=True).stdout.strip()
    match = re.search(r"LibreOffice\s+(\d+)\.(\d+)", version)
    if not match or tuple(map(int, match.groups())) < (25, 8):
        raise SystemExit(
            f"{version or 'Unknown LibreOffice version'} cannot validate PPTX embedded fonts. "
            "Use LibreOffice 25.8+ via SLIDES_SOFFICE; older versions substitute local fonts.")
    return version


def to_pdf(src: pathlib.Path, outdir: pathlib.Path) -> pathlib.Path:
    binary = soffice()
    version = require_embedded_font_import(binary)
    print(f"  renderer: {version}")
    profile = (outdir / "lo-profile").resolve()
    profile.mkdir(parents=True, exist_ok=True)
    subprocess.run([binary, f"-env:UserInstallation={profile.as_uri()}",
                    "--headless", "--norestore", "--convert-to", "pdf",
                    "--outdir", str(outdir), str(src)],
                   check=True, capture_output=True)
    return outdir / (src.stem + ".pdf")


def raster(pdf: pathlib.Path, outdir: pathlib.Path, tag: str) -> list:
    import pymupdf
    outdir.mkdir(parents=True, exist_ok=True)
    doc = pymupdf.open(str(pdf))
    out = []
    for i, page in enumerate(doc):
        zoom_x = W / page.rect.width
        zoom_y = H / page.rect.height
        pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom_x, zoom_y), alpha=False)
        p = outdir / f"{tag}-{i:02d}.png"
        pix.save(str(p))
        out.append(p)
    return out


def compare(a: pathlib.Path, b: pathlib.Path, diff_out: pathlib.Path = None) -> dict:
    """Mean absolute error and the share of pixels off by more than a shade."""
    from PIL import Image, ImageChops
    ia = Image.open(a).convert("RGB").resize((W, H), Image.LANCZOS)
    ib = Image.open(b).convert("RGB").resize((W, H), Image.LANCZOS)
    # A 4x box downsample before differencing. Two renderers never agree on
    # subpixel antialiasing, and on a slide that is mostly small text the raw
    # pixel diff saturates on glyph edges and stops telling you anything. What
    # survives a downsample is a real difference: a substituted face, a shape in
    # the wrong place, something missing.
    sa = ia.resize((W // 4, H // 4), Image.BOX)
    sb = ib.resize((W // 4, H // 4), Image.BOX)
    sd = ImageChops.difference(sa, sb).convert("L").histogram()
    sn = (W // 4) * (H // 4)
    coarse = sum(sd[25:]) / sn * 100
    d = ImageChops.difference(ia, ib)
    hist = d.convert("L").histogram()
    n = W * H
    mae = sum(i * c for i, c in enumerate(hist)) / n
    off = sum(hist[17:]) / n
    bad = sum(hist[64:]) / n
    if diff_out:
        from PIL import ImageOps
        ImageOps.invert(d.convert("L")).save(str(diff_out))
    return {"mae": mae, "off": off * 100, "bad": bad * 100, "coarse": coarse}


def main(argv=None):
    ap = argparse.ArgumentParser(prog="slides pptx-test", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("deck", nargs="?")
    ap.add_argument("--mode", default="hybrid", choices=["hybrid", "image", "native"])
    ap.add_argument("--text", default="block", choices=["block", "line"])
    ap.add_argument("--keep", help="working directory to keep the artifacts in")
    ap.add_argument("--report", help="write a side-by-side HTML here")
    a = ap.parse_args(argv)

    import slides as cli
    d = cli.resolve_deck(a.deck)
    work = pathlib.Path(a.keep) if a.keep else pathlib.Path(tempfile.mkdtemp(prefix="pptxtest-"))
    work.mkdir(parents=True, exist_ok=True)

    import pptx_export
    sync_playwright, binary = cli.playwright(False)
    target = work / "export.pptx"
    pptx_export.run(d.dir, (sync_playwright, binary, cli.CHROME_ARGS),
                    mode=a.mode, text_mode=a.text, out=str(target))

    names = sorted(d.slide_names())
    truth = {n: d.renders / f"{n}.png" for n in names}
    missing = [n for n, p in truth.items() if not p.exists()]
    if missing:
        raise SystemExit(f"no render for {', '.join(missing)}. Run `./slides render {d.rel}` first.")

    print("\nconverting through LibreOffice Impress ...")
    pptx_pdf = to_pdf(target, work)
    pptx_png = raster(pptx_pdf, work / "png", "pptx")

    floor_png = []
    if d.pdf.exists():
        floor_png = raster(d.pdf, work / "png", "floor")

    rows = []
    for i, n in enumerate(names):
        r = {"slide": n}
        r["pptx"] = compare(truth[n], pptx_png[i], work / "png" / f"diff-{i:02d}.png") \
            if i < len(pptx_png) else None
        r["floor"] = compare(truth[n], floor_png[i]) if i < len(floor_png) else None
        rows.append(r)

    print(f"\n\033[1m{d.rel}\033[0m  mode {a.mode}/{a.text}   "
          "%% of pixels off by more than one shade, against the deck's own render")
    print(f"  {'slide':22} {'pptx':>8} {'floor':>8}   {'delta':>8}   {'coarse':>8} {'cfloor':>8}")
    for r in rows:
        p = r["pptx"]["off"] if r["pptx"] else float("nan")
        f = r["floor"]["off"] if r["floor"] else 0.0
        pb = r["pptx"]["coarse"] if r["pptx"] else float("nan")
        fb = r["floor"]["coarse"] if r["floor"] else 0.0
        mark = "\033[32m" if pb - fb < 1 else ("\033[33m" if pb - fb < 4 else "\033[31m")
        print(f"  {r['slide']:22} {p:7.2f}% {f:7.2f}%   {p - f:+7.2f}   "
              f"{mark}{pb:7.2f}%\033[0m {fb:7.2f}%")
    ps = [r["pptx"]["off"] for r in rows if r["pptx"]]
    fs = [r["floor"]["off"] for r in rows if r["floor"]]
    pbs = [r["pptx"]["coarse"] for r in rows if r["pptx"]]
    fbs = [r["floor"]["coarse"] for r in rows if r["floor"]]
    if ps:
        print(f"\n  mean off-by-a-shade   pptx {sum(ps)/len(ps):.2f}%  vs chromium-pdf floor "
              f"{(sum(fs)/len(fs) if fs else 0):.2f}%  "
              f"(+{sum(ps)/len(ps) - (sum(fs)/len(fs) if fs else 0):.2f})")
        print(f"  mean coarse (4x down) pptx {sum(pbs)/len(pbs):.2f}%  vs chromium-pdf floor "
              f"{(sum(fbs)/len(fbs) if fbs else 0):.2f}%  "
              f"(+{sum(pbs)/len(pbs) - (sum(fbs)/len(fbs) if fbs else 0):.2f})")
    print(f"\n  artifacts: {work}")

    if a.report:
        html = ["<!doctype html><meta charset=utf-8><title>pptx fidelity</title>",
                "<style>body{font:14px system-ui;background:#111;color:#eee;padding:24px}"
                "h2{font-size:15px;margin:28px 0 8px}img{width:32%;border:1px solid #333}"
                "table{border-collapse:collapse;margin-bottom:20px}td,th{padding:4px 10px;"
                "border-bottom:1px solid #333;text-align:right}th:first-child,td:first-child"
                "{text-align:left}</style>",
                f"<h1>{d.rel} - pptx fidelity, mode {a.mode}/{a.text}</h1>",
                "<table><tr><th>slide</th><th>pptx</th><th>floor</th><th>delta</th></tr>"]
        for r in rows:
            p = r["pptx"]["off"] if r["pptx"] else 0
            f = r["floor"]["off"] if r["floor"] else 0
            html.append(f"<tr><td>{r['slide']}</td><td>{p:.2f}%</td><td>{f:.2f}%</td>"
                        f"<td>{p-f:+.2f}</td></tr>")
        html.append("</table>")
        for i, n in enumerate(names):
            html.append(f"<h2>{n} &mdash; html render / pptx via impress / difference</h2>")
            html.append(f'<img src="{truth[n]}"><img src="{work}/png/pptx-{i:02d}.png">'
                        f'<img src="{work}/png/diff-{i:02d}.png">')
        pathlib.Path(a.report).write_text("\n".join(html))
        print(f"  report:    {a.report}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
