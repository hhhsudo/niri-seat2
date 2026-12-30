# Shared by seat2 and seat2-app. Settings live in ~/.config/seat2/config (see config.example).
SEAT2_CONFIG=${SEAT2_CONFIG:-${XDG_CONFIG_HOME:-$HOME/.config}/seat2/config}
# shellcheck source=/dev/null
[[ -r $SEAT2_CONFIG ]] && source "$SEAT2_CONFIG"
P2=${SEAT2_USER:-player2}
LOG=${XDG_STATE_HOME:-$HOME/.local/state}/seat2.log
