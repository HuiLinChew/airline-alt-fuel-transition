"""Colours and layout for the slide figures, so every figure in the deck looks the same.

Each colour has a meaning and three shades: a pale tint for areas, a main shade for bars and
lines, and a dark ink for text. Colours were checked for colour-blind readers in the pairs
they appear in (blue/purple, blue/green, green/rose). Five colours carry meaning; apricot is a
spare that is never used next to green.

    grey     kerosene, the all-kerosene baseline
    blue     LH2 (light to dark blue = more re-timing allowed)
    purple   LCH4 (methane), for later
    green    a saving, a cost going down
    rose     an extra cost, a cost going up

The central scenario is marked with a white ring in the ink of the line it sits on, and a
label, never with a colour of its own. No titles inside figures: the slide has them.
"""

import matplotlib.pyplot as plt

TEXT, MUTED, GRID, AXIS = "#1F2937", "#475569", "#E8ECF1", "#94A3B8"

GREY_TINT, GREY, GREY_INK = "#F0F2F4", "#B4BDCA", "#475569"
BLUE_TINT, BLUE, BLUE_INK = "#E2F1FC", "#6DB8EE", "#1F6FB2"
BLUE_MID, BLUE_DARK = "#3489D6", "#174F86"                  # more re-timing = darker
PURPLE_TINT, PURPLE, PURPLE_INK = "#E8E3F7", "#8A74D8", "#5A43B8"
GREEN_TINT, GREEN, GREEN_INK = "#E0F4E9", "#62C98F", "#1E8158"
ROSE_TINT, ROSE, ROSE_INK = "#FAE1E8", "#E5698A", "#B33558"
APRICOT_TINT, APRICOT, APRICOT_INK = "#FDF0E4", "#F5B27A", "#A55418"

# A few extras for particular marks
BLUE_LABEL = "#3D9BE3"    # text beside a light-blue line: a little darker so it reads
ROUTE_GREY = "#8F939A"    # kerosene routes next to LH2 ones on maps: neutral, never bluish
SLATE = "#334155"         # neutral marks that aren't a fuel (an aircraft, a bubble)
GUIDE = "#CBD5E1"         # faint guide lines (the scenarios' carbon prices)

SIZE = (11, 6.2)                       # 16:9, fills most of a slide
MAP_SIZE = (10, 8)                     # Europe maps, cropped to the map and its key
HALF = (6.6, 4.9)                      # two charts across a slide
LINE_FRAME = [0.105, 0.15, 0.745, 0.80]   # plot area with room on the right for line labels
BAR_FRAME = [0.105, 0.15, 0.86, 0.80]     # plot area for bar charts
# Fixed plot areas (not a tight crop) so figures that build on each other line up exactly

RC = {
    "font.family": "Inter", "font.size": 15, "axes.labelsize": 15, "xtick.labelsize": 14,
    "ytick.labelsize": 14, "axes.edgecolor": AXIS, "axes.labelcolor": TEXT, "xtick.color": MUTED,
    "ytick.color": MUTED, "axes.spines.top": False, "axes.spines.right": False,
    "figure.facecolor": "white", "axes.facecolor": "white", "savefig.facecolor": "white",
}


def figure(frame=LINE_FRAME, size=SIZE):
    """A new slide figure with one plot area at a fixed place."""
    plt.rcParams.update(RC)   # set here, as altfuel.plots sets its own style when imported
    fig = plt.figure(figsize=size)
    return fig, fig.add_axes(frame)


def panel_figure(size, frame):
    """A smaller chart for two or three on a slide: slightly smaller tick and axis labels, so
    they come out about the same size as on a full-width chart once placed."""
    plt.rcParams.update({**RC, "xtick.labelsize": 12.5, "ytick.labelsize": 12.5, "axes.labelsize": 13.5})
    fig = plt.figure(figsize=size)
    return fig, fig.add_axes(frame)


def map_figure():
    """A new Europe map figure (save it with crop=True)."""
    plt.rcParams.update(RC)
    return plt.subplots(figsize=MAP_SIZE)


def finish(ax, grid_axis="y"):
    """Light grid behind the data, no tick marks."""
    ax.grid(axis=grid_axis, color=GRID, lw=1)
    ax.set_axisbelow(True)
    ax.tick_params(length=0, pad=8)


def save(fig, path, crop=False):
    """Save at slide resolution and close. Charts keep their fixed frame (so builds line up);
    maps and diagrams are cropped to what's drawn, keys included."""
    fig.savefig(path, dpi=200, facecolor="white", bbox_inches="tight" if crop else None)
    plt.close(fig)


def ring(ax, x, y, colour=BLUE_INK):
    """The marker for a chosen point: a white dot ringed in the line's ink."""
    ax.scatter([x], [y], s=120, color="white", edgecolor=colour, lw=2.8, zorder=6)
