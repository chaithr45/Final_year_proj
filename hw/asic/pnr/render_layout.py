# Render a GDS layout to a PNG with KLayout in batch mode (a picture for the README and the paper; not a check).
# Usage: klayout -b -r hw/asic/pnr/render_layout.py -rd gds=<file.gds> -rd png=<file.png> [-rd lyp=<layers.lyp>]
import os

import pya

g = globals()
gds, png, lyp = g.get("gds"), g.get("png"), g.get("lyp", "")
view = pya.LayoutView()
view.set_config("background-color", "#ffffff")
view.set_config("grid-visible", "false")
view.load_layout(gds, True)
if lyp and os.path.exists(lyp):
    view.load_layer_props(lyp)
view.max_hier()
view.zoom_fit()
view.save_image(png, 1600, 1600)
print(f"wrote {png}")
