# niri as the first player's desktop. Window placement comes from the user's config (examples/niri.kdl).
HOST_SHIM=1  # niri lacks a protocol nested KWin needs; see spb-shim.c
host_prepare() { :; }
