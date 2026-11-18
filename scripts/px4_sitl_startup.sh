#!/bin/sh
# Executed by PX4 only inside the isolated simulation launcher.
[ "$F450_SIMULATION_ONLY" = 1 ] || exit 1
. etc/init.d-posix/rcS
startup_status=$?
[ "$startup_status" -eq 0 ] || exit "$startup_status"
# Apply after the airframe defaults. Setting a value equal to a compiled default
# before the airframe runs does not protect it against a later set-default.
param set COM_RC_IN_MODE 4 || exit 1
param set COM_RCL_EXCEPT 4 || exit 1
param set NAV_DLL_ACT 0 || exit 1
param set COM_OF_LOSS_T 1.0 || exit 1
param set COM_OBL_RC_ACT 4 || exit 1
param set COM_DISARM_LAND 2.0 || exit 1
param compare COM_RC_IN_MODE 4 || exit 1
param compare COM_RCL_EXCEPT 4 || exit 1
param compare NAV_DLL_ACT 0 || exit 1
param compare COM_OF_LOSS_T 1.0 || exit 1
param compare COM_OBL_RC_ACT 4 || exit 1
param compare COM_DISARM_LAND 2.0 || exit 1
if [ "${F450_V2:-0}" = 1 ]; then
    . "$F450_RUN_DIR/experiment-parameters.sh"
fi
{
    param show COM_RC_IN_MODE
    param show COM_RCL_EXCEPT
    param show NAV_DLL_ACT
    param show COM_OF_LOSS_T
    param show COM_OBL_RC_ACT
    param show COM_DISARM_LAND
    param show UXRCE_DDS_DOM_ID
} > "$F450_RUN_DIR/verified-parameters.txt"
touch "$F450_RUN_DIR/startup-ready"
