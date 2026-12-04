# This file is sourced before Maven starts Java. The original hook is unchanged.
if [ "${SSTACK_MAVEN_WORKER:-}" != 1 ]; then
    _sstack_route=$("${SSTACK_MAVEN_CLIENT:?sStack client entry is missing}" classify --launcher "$0" -- "$@") || exit $?
    if [ "$_sstack_route" = remote ]; then
        exec "$SSTACK_MAVEN_CLIENT" run --launcher "$0" -- "$@"
    fi
    unset _sstack_route
fi
