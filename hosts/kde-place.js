// Puts the second player's desktop fullscreen on their monitor. Loaded into the first player's KWin.
var wanted = "@OUTPUT@"; // SEAT2_OUTPUT; empty = the first monitor that is not the primary one
var previous = null;     // the window that had focus before ours appeared

function secondOutput() {
    var all = workspace.screenOrder;
    for (var i = 0; i < all.length; i++) {
        if (wanted ? all[i].name == wanted : i > 0) return all[i];
    }
    print("seat2: no monitor " + (wanted || "besides the primary one"));
    return null;
}

// Match by title: nested KWin sends no app id, and the class is empty for another user's process.
function isSeat2(w) {
    return String(w.caption).indexOf("KDE Wayland Compositor") == 0;
}

// Keep the first player's cursor on their own monitor while the second desktop is open. KWin's edge
// barrier works on every edge, so this needs exactly two monitors, and it stays off while the cursor
// is on the second one: it can always leave, but not come back.
var LOCKED = 1000000;
var seat2 = null, seat2Output = null;
// The user's own settings. Corners have a separate, weaker barrier; without it they count as edges.
var barrier = options.edgeBarrier >= LOCKED ? 100 : options.edgeBarrier;
var corner = options.edgeBarrier >= LOCKED ? true : options.cornerBarrier;

function guardCursor() {
    var lock = false;
    if (seat2 && workspace.screenOrder.length == 2) {
        var g = seat2Output.geometry, c = workspace.cursorPos;
        lock = !(c.x >= g.x && c.x < g.x + g.width && c.y >= g.y && c.y < g.y + g.height);
    }
    var value = lock ? LOCKED : barrier;
    var valueCorner = lock ? false : corner;
    if (options.edgeBarrier != value) options.edgeBarrier = value;
    if (options.cornerBarrier != valueCorner) options.cornerBarrier = valueCorner;
}

function place(w) {
    if (isSeat2(w)) {
        var out = secondOutput();
        if (!out) return;
        seat2 = w;
        seat2Output = out;
        guardCursor();
        workspace.sendClientToScreen(w, out);
        w.fullScreen = true;
        w.onAllDesktops = true; // switching virtual desktops must not hide it
        w.skipSwitcher = true;  // nor should Alt+Tab land on it
        w.skipPager = true;
        if (previous && workspace.activeWindow == w) workspace.activeWindow = previous;
    } else if (String(w.resourceClass) == "steam" && String(w.caption).indexOf("Big Picture") >= 0) {
        workspace.sendClientToScreen(w, workspace.screenOrder[0]);
        w.fullScreen = true;
    }
}

previous = workspace.activeWindow;
workspace.windowActivated.connect(function (w) {
    if (w && !isSeat2(w)) previous = w;
});
workspace.windowRemoved.connect(function (w) {
    if (w == previous) previous = null;
    if (w == seat2) seat2 = null;
    guardCursor();
});
workspace.cursorPosChanged.connect(guardCursor);
workspace.screensChanged.connect(guardCursor);
workspace.windowAdded.connect(place);
workspace.windowList().forEach(place); // Steam may already be open
